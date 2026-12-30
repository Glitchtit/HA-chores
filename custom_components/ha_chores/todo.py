"""Chores – Todo list entities for HA (per-person chore lists)."""

from __future__ import annotations
from datetime import date

import httpx
from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.ssl import get_default_context

from .const import DOMAIN
from .coordinator import ChoresCoordinator


def _parse_due(value) -> date | None:
    """Parse an instance's due_date, returning None when it is missing or unusable."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: ChoresCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for person in coordinator.data.get("persons", []):
        entities.append(ChoresPersonTodo(coordinator, entry, person))
    async_add_entities(entities)


class ChoresPersonTodo(CoordinatorEntity, TodoListEntity):
    """A per-person chore todo list synced from the add-on.

    Checking an item off completes the chore; deleting it skips that occurrence.
    A chore's smaller tasks are items of their own ("<instance id>:<task name>"),
    in the list of the person they belong to; checking one off ticks it.
    """

    _attr_supported_features = (
        TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, coordinator, entry, person):
        super().__init__(coordinator)
        self._person_id = person["entity_id"]
        name_slug = person["name"].lower().replace(" ", "_")
        self._attr_unique_id = f"{entry.entry_id}_{name_slug}_todo"
        self._attr_name = f"Chores {person['name']}"

    @property
    def todo_items(self) -> list[TodoItem]:
        items = []
        for inst in self.coordinator.data.get("instances", []):
            for task in inst.get("subtasks") or []:
                owner = task.get("person") or inst.get("assigned_to")
                if owner == self._person_id and not task["done"]:
                    items.append(TodoItem(
                        uid=f"{inst['id']}:{task['name']}",
                        summary=f"{task['name']} ({inst.get('chore_name', 'Chore').strip()})",
                        due=_parse_due(inst.get("due_date")),
                        status=TodoItemStatus.NEEDS_ACTION,
                    ))
            if inst.get("assigned_to") != self._person_id:
                continue
            status = (
                TodoItemStatus.COMPLETED
                if inst.get("status") == "completed"
                else TodoItemStatus.NEEDS_ACTION
            )
            items.append(TodoItem(
                uid=str(inst["id"]),
                summary=f"{inst.get('chore_icon', '🧹')} {inst.get('chore_name', 'Chore')}",
                due=_parse_due(inst.get("due_date")),
                status=status,
            ))
        return items

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Complete the chore, or tick the smaller task, that was checked off."""
        if item.status != TodoItemStatus.COMPLETED:
            raise HomeAssistantError("Chores can only be checked off here; edit them in the Chores app")
        instance_id, _, task = item.uid.partition(":")
        if task:
            action, body = "subtask", {"name": task, "done": True, "person_id": self._person_id}
        else:
            action, body = "complete", {"completed_by": self._person_id, "notes": "Completed via HA Todo"}
        try:
            async with httpx.AsyncClient(verify=get_default_context(), timeout=10) as client:
                resp = await client.post(
                    f"{self.coordinator.addon_url}/api/assignments/{instance_id}/{action}", json=body
                )
                resp.raise_for_status()
        except (httpx.HTTPError, OSError) as exc:
            raise HomeAssistantError(f"Could not complete '{item.summary}' in Chores: {exc}") from exc
        await self.coordinator.async_refresh()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Skip chores when deleted from todo list."""
        if any(":" in uid for uid in uids):
            raise HomeAssistantError("Smaller tasks can't be deleted here; edit the chore in the Chores app")
        try:
            async with httpx.AsyncClient(verify=get_default_context(), timeout=10) as client:
                for uid in uids:
                    resp = await client.post(f"{self.coordinator.addon_url}/api/assignments/{uid}/skip")
                    resp.raise_for_status()
        except (httpx.HTTPError, OSError) as exc:
            raise HomeAssistantError(f"Could not skip chores in Chores: {exc}") from exc
        await self.coordinator.async_refresh()
