import React from "react";
import { RoundFace } from "./CharacterAvatar";
import { PhoneIcon } from "./Icons";

export function WelcomeScreen({ onStart }: { onStart: () => void }) {
  return (
    <main className="welcome">
      <div className="welcome-wordmark">Callback</div>
      <div className="welcome-stage" aria-hidden="true">
        <div className="welcome-collage">
          <RoundFace faceId="meera" size={124} className="welcome-meera" />
          <RoundFace faceId="rajesh" size={124} className="welcome-rajesh" />
          <RoundFace faceId="papa" size={190} className="welcome-papa" />
          <span className="welcome-badge">
            <PhoneIcon size={28} />
          </span>
        </div>
      </div>
      <div className="welcome-copy">
        <h1>Practise the calls you keep putting off.</h1>
        <p>The best way to get good at hard conversations is to have them.</p>
        <button type="button" className="btn-primary" onClick={onStart}>
          Start
        </button>
      </div>
    </main>
  );
}
