import { useCallback, useEffect, useRef, useState } from "react";

const apiCache = new Map();

async function fetchJson(path) {
  const res = await fetch(path, { headers: { Accept: "application/json" } });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body && body.detail) detail = body.detail;
    } catch (e) {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export function clearApiCache() {
  apiCache.clear();
}

export function useApi(path) {
  const [state, setState] = useState(() => {
    const cached = path ? apiCache.get(path) : null;
    return { data: cached || null, loading: !cached, error: null, refreshing: false };
  });
  const pathRef = useRef(path);
  pathRef.current = path;

  const load = useCallback(async (force = false) => {
    const p = pathRef.current;
    if (!p) return;
    if (!force && apiCache.has(p)) {
      setState({ data: apiCache.get(p), loading: false, error: null, refreshing: false });
      return;
    }
    setState((s) => ({ ...s, loading: !s.data, refreshing: !!s.data, error: null }));
    try {
      const data = await fetchJson(p);
      apiCache.set(p, data);
      if (pathRef.current === p) {
        setState({ data, loading: false, error: null, refreshing: false });
      }
    } catch (err) {
      if (pathRef.current === p) {
        setState((s) => ({ ...s, loading: false, refreshing: false, error: err.message || "Fehler beim Laden" }));
      }
    }
  }, []);

  useEffect(() => {
    if (!path) return;
    const cached = apiCache.get(path);
    setState({ data: cached || null, loading: !cached, error: null, refreshing: false });
    let alive = true;
    fetchJson(path)
      .then((data) => {
        if (!alive) return;
        apiCache.set(path, data);
        setState({ data, loading: false, error: null, refreshing: false });
      })
      .catch((err) => {
        if (!alive) return;
        setState((s) => ({ ...s, loading: false, refreshing: false, error: s.data ? null : err.message || "Fehler beim Laden" }));
      });
    return () => {
      alive = false;
    };
  }, [path]);

  return { ...state, reload: () => load(true) };
}

export function useOnline() {
  const [online, setOnline] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine));
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

export function useFavorites() {
  const key = "pw-favorites";
  const [favs, setFavs] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? new Set(JSON.parse(raw)) : new Set();
    } catch (e) {
      return new Set();
    }
  });
  const toggle = useCallback((slug) => {
    setFavs((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      try {
        localStorage.setItem(key, JSON.stringify([...next]));
      } catch (e) {
        /* ignore */
      }
      return next;
    });
  }, []);
  return [favs, toggle];
}
