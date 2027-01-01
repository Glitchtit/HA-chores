import { useEffect, useState } from 'react';
import Dialog from './Dialog';

/* CHANGELOG entries are injected at build time by vite.config.js. Each entry
 * is { version: "X.Y.Z", body: "..." }. The build also injects __APP_ID__,
 * which scopes the localStorage key so multiple HA-apps don't trample each
 * other's last-seen markers. */
// eslint-disable-next-line no-undef
const CHANGELOG = (typeof __APP_CHANGELOG__ !== 'undefined') ? __APP_CHANGELOG__ : [];
// eslint-disable-next-line no-undef
const APP_ID = (typeof __APP_ID__ !== 'undefined') ? __APP_ID__ : 'app';
const STORAGE_KEY = `${APP_ID}_whatsnew_lastSeen`;

function cmpVersion(a, b) {
  const pa = a.split('.').map(Number);
  const pb = b.split('.').map(Number);
  for (let i = 0; i < 3; i++) {
    const da = pa[i] || 0;
    const db = pb[i] || 0;
    if (da !== db) return da - db;
  }
  return 0;
}

/** Tiny markdown-bullet renderer: keeps `- item` and plain paragraphs.
 * Anything fancier (bold, links) renders as plain text — the changelog
 * format in this repo is plain bullet lists so that's all we need. */
function renderBody(body) {
  const blocks = [];
  let listItems = null;
  const flushList = () => {
    if (listItems) {
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="list-disc list-outside ml-5 space-y-1 text-gray-300">
          {listItems.map((t, i) => <li key={i}>{t}</li>)}
        </ul>
      );
      listItems = null;
    }
  };
  for (const line of body.split('\n')) {
    const trimmed = line.trimEnd();
    if (trimmed.startsWith('- ')) {
      if (!listItems) listItems = [];
      listItems.push(trimmed.slice(2));
    } else if (trimmed.length === 0) {
      flushList();
    } else {
      flushList();
      blocks.push(
        <p key={`p-${blocks.length}`} className="text-gray-300">{trimmed}</p>
      );
    }
  }
  flushList();
  return blocks;
}

export default function WhatsNewModal() {
  const entries = CHANGELOG;
  const currentVersion = entries[0]?.version || null;
  const [show, setShow] = useState(false);
  const [newEntries, setNewEntries] = useState([]);

  useEffect(() => {
    if (!currentVersion) return;
    const lastSeen = localStorage.getItem(STORAGE_KEY);
    if (lastSeen === currentVersion) return;
    if (!lastSeen) {
      // First visit ever — silently mark current as seen, don't show all history
      localStorage.setItem(STORAGE_KEY, currentVersion);
      return;
    }
    const toShow = entries.filter((e) => cmpVersion(e.version, lastSeen) > 0);
    if (toShow.length === 0) {
      localStorage.setItem(STORAGE_KEY, currentVersion);
      return;
    }
    setNewEntries(toShow);
    setShow(true);
  }, [currentVersion]);

  const dismiss = () => {
    if (currentVersion) localStorage.setItem(STORAGE_KEY, currentVersion);
    setShow(false);
  };

  if (!show || newEntries.length === 0) return null;

  return (
    <Dialog title="What’s new" onClose={dismiss} wide>
      <div className="space-y-5">
        {newEntries.map((e) => (
          <section key={e.version} className="space-y-2">
            <h3 className="font-bold text-candle">Version {e.version}</h3>
            {renderBody(e.body)}
          </section>
        ))}
      </div>
      <button type="button" onClick={dismiss} className="btn-main mt-6 w-full">Got it</button>
    </Dialog>
  );
}
