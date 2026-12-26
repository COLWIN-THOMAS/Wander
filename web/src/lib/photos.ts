'use client';

/** Trip photos live only in this browser (IndexedDB) — private, free, and nothing is uploaded. */
export interface TripPhoto { id: string; tripId: string; day: number; blob: Blob; createdAt: number }

const DB = 'wander';
const STORE = 'photos';

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => {
      const store = req.result.createObjectStore(STORE, { keyPath: 'id' });
      store.createIndex('tripId', 'tripId');
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function tx<T>(mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  return open().then((db) => new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const req = run(t.objectStore(STORE));
    t.oncomplete = () => resolve(req ? req.result : undefined);
    t.onerror = () => reject(t.error);
  }));
}

export async function listPhotos(tripId: string): Promise<TripPhoto[]> {
  const all = await tx<TripPhoto[]>('readonly', (s) => s.index('tripId').getAll(tripId));
  return (all ?? []).sort((a, b) => a.day - b.day || a.createdAt - b.createdAt);
}

/** Shrinks to at most 1600px on the long side so a whole trip fits comfortably in browser storage. */
async function shrink(file: File): Promise<Blob> {
  const bmp = await createImageBitmap(file);
  const scale = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bmp.width * scale);
  canvas.height = Math.round(bmp.height * scale);
  canvas.getContext('2d')!.drawImage(bmp, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob((b) => resolve(b ?? file), 'image/jpeg', 0.85));
}

export async function addPhotos(tripId: string, day: number, files: FileList | File[]): Promise<void> {
  const blobs = await Promise.all(Array.from(files).filter((f) => f.type.startsWith('image/')).map(shrink));
  const now = Date.now();
  await tx('readwrite', (s) => {
    blobs.forEach((blob, i) => s.put({ id: crypto.randomUUID(), tripId, day, blob, createdAt: now + i }));
  });
}

export async function deletePhoto(id: string): Promise<void> {
  await tx('readwrite', (s) => s.delete(id));
}

export function blobToDataUrl(b: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(r.error);
    r.readAsDataURL(b);
  });
}
