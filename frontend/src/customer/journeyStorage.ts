import type {Controls, Item} from '../types';
import {MEMBER_MODE} from '../memberSession';
import {readOrCreateCustomerId} from './identity';
export type Page = 'start' | 'settings' | 'search' | 'complete';
export type Selection = {kind:'item'|'outfit';items:Item[];budget?:number;catalogVersion:string;requestId?:string};
export type Journey = {
  controls: Controls; order: 'personal' | 'similarity';
  query: string; photo?: {bytes: string; name: string};
  comparing: boolean; selected: string[];
  selection?: Selection;
};
export type Resume = Journey & {page: Page};
const STYLE_MODE = import.meta.env.VITE_STYLE_V2 === '1';
const MARKER = MEMBER_MODE?'member_journey_v1':STYLE_MODE ? 'customer_journey_style_v2' : 'customer_journey_v1';
const DATABASE = MEMBER_MODE?'member-journey-v1':STYLE_MODE ? 'customer-journey-style-v2' : 'customer-journey-v1';
const STORE = 'tabs';
const SCHEMA_VERSION = 1;
let connection: Promise<IDBDatabase> | undefined;
let writes: Promise<unknown> = Promise.resolve();

function database(): Promise<IDBDatabase> {
  if (!connection) connection = new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, SCHEMA_VERSION);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  return connection;
}

function marker() {
  try { return JSON.parse(sessionStorage.getItem(MARKER) || 'null'); } catch { return null; }
}

function tabKey(user: string) {
  const saved = marker();
  if (saved?.user === user && typeof saved.tab === 'string') return saved.tab;
  const tab = crypto.randomUUID();
  sessionStorage.setItem(MARKER, JSON.stringify({user, tab, page: 'settings', complete: false}));
  return tab;
}

export function markPage(user: string, page: Page) {
  const tab = tabKey(user);
  sessionStorage.setItem(MARKER, JSON.stringify({user, tab, page, complete: page !== 'start'}));
}

export function saveJourney(user: string, snapshot: Journey): Promise<void> {
  // IndexedDB also handles valid uploads larger than sessionStorage's quota.
  const key = tabKey(user);
  writes = writes.catch(() => {}).then(async () => {
    const db = await database();
    return new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite');
      transaction.objectStore(STORE).put({version: SCHEMA_VERSION, user, ...snapshot}, key);
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  });
  return writes as Promise<void>;
}

export async function loadJourney(): Promise<Resume | undefined> {
  // A fresh/copied link always opens the welcome screen, never a later step.
  const navigation = performance.getEntriesByType?.('navigation')[0] as PerformanceNavigationTiming | undefined;
  if (navigation?.type !== 'reload') {
    // A new tab can inherit an opener's sessionStorage; give the new visit its
    // own snapshot rather than sharing/overwriting that tab's search state.
    try { sessionStorage.removeItem(MARKER); } catch {}
    return;
  }
  const saved = marker(), user = readOrCreateCustomerId();
  if (!saved?.complete || saved.user !== user) return;
  try {
    const db = await database();
    const value = await new Promise<any>((resolve, reject) => {
      const request = db.transaction(STORE).objectStore(STORE).get(saved.tab);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    if (value?.version !== SCHEMA_VERSION || value.user !== user || !value.controls ||
        !['personal', 'similarity'].includes(value.order) || typeof value.query !== 'string' ||
        !Array.isArray(value.selected)) return;
    const selection = value.selection;
    const complete = saved.page === 'complete' && ['item','outfit'].includes(selection?.kind) &&
      Array.isArray(selection?.items) && selection.items.length > 0 &&
      selection.items.every((item:Item) => typeof item.item_id === 'string' && typeof item.price === 'number');
    return {...value, page: complete ? 'complete' : ['search','complete'].includes(saved.page) ? 'search' : 'settings'};
  } catch { return; }
}
