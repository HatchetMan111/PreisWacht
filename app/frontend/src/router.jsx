import { createContext, useCallback, useContext, useEffect, useState } from "react";

const RouterCtx = createContext({ path: "/", navigate: () => {} });

export function RouterProvider({ children }) {
  const [path, setPath] = useState(() => window.location.pathname + window.location.search);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname + window.location.search);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((to, { replace = false } = {}) => {
    if (to === window.location.pathname + window.location.search) return;
    if (replace) window.history.replaceState(null, "", to);
    else window.history.pushState(null, "", to);
    setPath(window.location.pathname + window.location.search);
    // Filter-Updates (replace) dürfen die Scrollposition nicht zurücksetzen.
    if (!replace) window.scrollTo({ top: 0, behavior: "auto" });
  }, []);

  return <RouterCtx.Provider value={{ path, navigate }}>{children}</RouterCtx.Provider>;
}

export function useRouter() {
  return useContext(RouterCtx);
}

export function Link({ to, className, children, onClick, ...rest }) {
  const { navigate } = useRouter();
  return (
    <a
      href={to}
      className={className}
      onClick={(e) => {
        if (onClick) onClick(e);
        if (e.defaultPrevented) return;
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
        e.preventDefault();
        navigate(to);
      }}
      {...rest}
    >
      {children}
    </a>
  );
}

function safeDecode(value) {
  try {
    return decodeURIComponent(value);
  } catch (e) {
    return value;
  }
}

export function parseQuery(search) {
  const out = {};
  const qs = (search || "").replace(/^\?/, "");
  if (!qs) return out;
  for (const part of qs.split("&")) {
    if (!part) continue;
    const idx = part.indexOf("=");
    const rawKey = idx >= 0 ? part.slice(0, idx) : part;
    const rawVal = idx >= 0 ? part.slice(idx + 1) : "";
    const k = safeDecode(rawKey.replace(/\+/g, " "));
    if (!k) continue;
    out[k] = safeDecode(rawVal.replace(/\+/g, " "));
  }
  return out;
}
