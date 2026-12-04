import React from "react";
import ReactDOM from "react-dom/client";
import { PublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import App from "./App";
import "./styles.css";

const clientId = import.meta.env.VITE_ENTRA_CLIENT_ID;
const tenantId = import.meta.env.VITE_ENTRA_TENANT_ID;
if (!clientId || !tenantId) {
  throw new Error("Set VITE_ENTRA_CLIENT_ID and VITE_ENTRA_TENANT_ID in the Lab 06 .env file.");
}

const msal = new PublicClientApplication({
  auth: {
    clientId,
    authority: `https://login.microsoftonline.com/${tenantId}`,
    redirectUri: window.location.origin,
  },
  cache: {
    cacheLocation: "sessionStorage",
  },
});

await msal.initialize();

const root = document.getElementById("root");
if (!root) throw new Error("The app root element is missing.");

ReactDOM.createRoot(root).render(
  <React.StrictMode>
    <MsalProvider instance={msal}>
      <App />
    </MsalProvider>
  </React.StrictMode>,
);
