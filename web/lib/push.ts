"use client";

// Web Push: el service worker (/sw.js) muestra las alertas del job `alerts` de la API.
import { api } from "./api";

export type EstadoPush = "no_soportado" | "denegado" | "activo" | "inactivo";

export function pushSoportado(): boolean {
  return typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function claveAUint8(base64: string): Uint8Array<ArrayBuffer> {
  const pad = "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob((base64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export async function estadoPush(): Promise<EstadoPush> {
  if (!pushSoportado()) return "no_soportado";
  if (Notification.permission === "denied") return "denegado";
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  return sub ? "activo" : "inactivo";
}

export async function activarPush(): Promise<void> {
  if (!pushSoportado()) throw new Error("Este navegador no admite notificaciones. En iPhone, instala la app primero.");
  const permiso = await Notification.requestPermission();
  if (permiso !== "granted") throw new Error("Permiso de notificaciones denegado.");
  const { key } = await api<{ key: string }>("/push/vapid-public-key");
  const reg = await navigator.serviceWorker.ready;
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: claveAUint8(key) }));
  const json = sub.toJSON();
  await api("/push/subscribe", {
    method: "POST",
    json: { endpoint: json.endpoint, keys: { p256dh: json.keys?.p256dh, auth: json.keys?.auth } },
  });
}

export async function desactivarPush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  await api("/push/subscribe", { method: "DELETE", json: { endpoint: sub.endpoint } }).catch(() => {});
  await sub.unsubscribe();
}
