"""The CI fence for pet wish pull requests (.github/scripts/pet-fence.sh)."""

import json
import pathlib
import subprocess

import pytest

FENCE = pathlib.Path(__file__).resolve().parents[3] / ".github" / "scripts" / "pet-fence.sh"
CONFIG = {"name": "Chores", "version": "0.14.0", "privileged": []}


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def _write(repo, path, text):
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    _write(tmp_path, "chores/config.json", json.dumps(CONFIG, indent=2) + "\n")
    _write(tmp_path, "chores/app/scheduler.py", "x = 1\n")
    _write(tmp_path, "chores/app/pet_growth_shipped.json", '{"shipped": []}\n')
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def _change(repo, files, moves=()):
    for src, dst in moves:
        _git(repo, "mv", src, dst)
    for path, text in files.items():
        _write(repo, path, text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "change")
    return _git(repo, "rev-parse", "HEAD").strip()


def _fence(repo, head, branch="pet-growth/wish-1"):
    base = _git(repo, "rev-parse", "main").strip()
    return subprocess.run(["bash", str(FENCE), base, head, branch], cwd=repo, capture_output=True, text=True)


def _branch(repo):
    _git(repo, "checkout", "-q", "-b", "work")


def test_pet_files_pass(repo):
    _branch(repo)
    head = _change(repo, {"chores/app/pet_paint.py": "y = 2\n", "chores/app/routers/pet_paint.py": "",
                          "chores/frontend/src/utils/petLife.js": "", "chores/CHANGELOG.md": "## 0.14.1\n",
                          "chores/config.json": json.dumps({**CONFIG, "version": "0.14.1"}, indent=2) + "\n"})
    result = _fence(repo, head)
    assert result.returncode == 0, result.stdout + result.stderr


def test_other_files_fail(repo):
    _branch(repo)
    head = _change(repo, {"chores/app/scheduler.py": "x = 2\n"})
    result = _fence(repo, head)
    assert result.returncode == 1 and "chores/app/scheduler.py" in result.stdout


def test_a_rename_into_the_fence_fails(repo):
    _branch(repo)
    head = _change(repo, {}, moves=[("chores/app/scheduler.py", "chores/app/pet_scheduler.py")])
    result = _fence(repo, head)
    assert result.returncode == 1 and "chores/app/scheduler.py" in result.stdout


def test_config_may_only_change_its_version(repo):
    _branch(repo)
    head = _change(repo, {"chores/config.json":
                          json.dumps({**CONFIG, "version": "0.14.1", "privileged": ["SYS_ADMIN"]}) + "\n"})
    result = _fence(repo, head)
    assert result.returncode == 1 and "config.json" in result.stdout


def test_a_wish_on_another_branch_is_fenced_too(repo):
    _branch(repo)
    head = _change(repo, {"chores/app/pet_growth_shipped.json": '{"shipped": [1]}\n',
                          "chores/app/scheduler.py": "x = 3\n"})
    result = _fence(repo, head, branch="torvalds/daily-HA-chores-2026-12-22")
    assert result.returncode == 1 and "chores/app/scheduler.py" in result.stdout


def test_other_branches_are_not_fenced(repo):
    _branch(repo)
    head = _change(repo, {"chores/app/scheduler.py": "x = 2\n"})
    assert _fence(repo, head, branch="torvalds/daily-HA-chores-2026-12-22").returncode == 0


@pytest.mark.parametrize("path", ["chores/app/pet_wishes.py", "chores/app/pet_senses.py"])
def test_the_wish_filer_and_the_senses_are_outside_the_fence(repo, path):
    # pet_wishes.py files wishes on GitHub with the token, pet_senses.py reads Home Assistant
    _change(repo, {path: "x = 1\n"})  # on main
    _branch(repo)
    head = _change(repo, {path: "x = 2\n", "chores/app/pet_hobbies.py": "y = 1\n"})
    result = _fence(repo, head)
    assert result.returncode == 1 and path in result.stdout and "pet_hobbies.py" not in result.stdout
