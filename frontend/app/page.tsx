"use client";

import { useEffect, useState } from "react";

import { getHealth, type Health } from "@/lib/api";
import { config } from "@/lib/config";

export default function HomePage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setFailed(true));
  }, []);

  return (
    <main>
      <h1>
        {config.appName} {config.appVersion}
      </h1>
      {failed && <p role="alert">Cannot reach the API at {config.apiUrl}. Is it running?</p>}
      {health && (
        <p>
          API status: {health.status} ({health.name} {health.version})
        </p>
      )}
      {!failed && !health && <p>Checking the API...</p>}
    </main>
  );
}
