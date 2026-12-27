"use client";

import React, { useEffect, useState } from "react";
import { NpcAvatar } from "./CharacterAvatar";
import { PhoneIcon } from "./Icons";

export function WelcomeScreen({ onStart }: { onStart: () => void }) {
  const [isDesktop, setIsDesktop] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 960px)");
    const update = () => setIsDesktop(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const smallSize = isDesktop ? 210 : 124;
  const papaSize = isDesktop ? 330 : 190;
  const phoneIconSize = isDesktop ? 42 : 26;

  return (
    <div className="welcome-stage">
      <main className="welcome-shell">
        <div className="welcome-wordmark">Callback</div>

        <div className="welcome-grid">
          <div className="welcome-collage" aria-hidden="true">
            <div className="welcome-avatar-meera">
              <NpcAvatar scenarioId="raise" face="listening" size={smallSize} />
            </div>
            <div className="welcome-avatar-murthy">
              <NpcAvatar scenarioId="deposit" face="listening" size={smallSize} />
            </div>
            <div className="welcome-avatar-papa">
              <NpcAvatar scenarioId="papa" face="listening" size={papaSize} />
            </div>
            <div className="welcome-phone-badge">
              <PhoneIcon size={phoneIconSize} color="#0A0A0A" />
            </div>
          </div>

          <div className="welcome-left">
            <div className="welcome-copy">
              <h1 className="welcome-h1">Practise the calls you keep putting off.</h1>
              <p className="welcome-sub">
                The best way to get good at hard conversations is to have them.
              </p>
            </div>
            <div className="welcome-cta-wrap">
              <button type="button" className="btn-primary" onClick={onStart}>
                Start
              </button>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
