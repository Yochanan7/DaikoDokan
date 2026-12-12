import React from "react";
import { createRoot } from "react-dom/client";
import CanteenApp from "./CanteenApp";

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <CanteenApp />
  </React.StrictMode>
);
