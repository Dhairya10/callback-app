import React from "react";
import { copy } from "@/lib/copy";
import { RoundFace } from "./CharacterAvatar";
import { PhoneIcon } from "./Icons";

export function WelcomeScreen({ onStart }: { onStart: () => void }) {
  return (
    <main className="welcome">
      <div className="welcome-wordmark">{copy.app.name}</div>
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
        <h1>{copy.welcome.title}</h1>
        <p>{copy.welcome.detail}</p>
        <button type="button" className="btn-primary" onClick={onStart}>
          {copy.welcome.start}
        </button>
      </div>
    </main>
  );
}
