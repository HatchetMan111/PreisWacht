import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error) {
    // Nur in die Konsole, keine Telemetrie
    console.error("PreisWacht UI-Fehler:", error);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="state-block error" role="alert" style={{ margin: "48px auto", maxWidth: 640 }}>
          <div>
            <strong>Die Ansicht konnte nicht dargestellt werden.</strong>
            <div className="muted">
              Bitte die Seite neu laden. Die Daten auf dem Server sind davon nicht betroffen.
            </div>
            <button type="button" className="btn" style={{ marginTop: 12 }} onClick={() => window.location.reload()}>
              Seite neu laden
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>
);

// PWA-Service-Worker nur im Produktions-Build und nur im Secure Context (HTTPS/localhost)
if (import.meta.env.PROD && "serviceWorker" in navigator && window.isSecureContext) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      /* Service Worker optional – im LAN-HTTP nicht verfügbar */
    });
  });
}
