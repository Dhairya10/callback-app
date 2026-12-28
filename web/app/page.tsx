"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import type { CallResultPayload, CharacterId, ScenarioId, TrickId } from "@/lib/scenarios";
import { initTelemetry, trackEvent } from "@/lib/telemetry";
import { useCallSession } from "@/hooks/useCallSession";
import { useNavStack } from "@/hooks/useNavStack";
import { WelcomeScreen } from "@/components/WelcomeScreen";
import { CharacterPickScreen } from "@/components/CharacterPickScreen";
import { HomeInboxScreen } from "@/components/HomeInboxScreen";
import { TricksScreen } from "@/components/TricksScreen";
import { ChatScreen } from "@/components/ChatScreen";
import { CallScreen, EndCallConfirmModal } from "@/components/CallScreen";
import {
  DebriefScreen,
  ResultScreen,
  WaitFailedScreen,
  WaitReactScreen,
} from "@/components/OutcomeFlow";

const CHAR_STORAGE_KEY = "callback_character";
const EMPTY_READ_CHATS: Record<ScenarioId, boolean> = {
  raise: false,
  papa: false,
  deposit: false,
};

export default function CallbackApp() {
  const [character, setCharacter] = useState<CharacterId | null>(null);
  const [readChats, setReadChats] = useState<Record<ScenarioId, boolean>>(EMPTY_READ_CHATS);
  const [lastCallDurations, setLastCallDurations] = useState<Partial<Record<ScenarioId, number>>>({});
  const [showEndModal, setShowEndModal] = useState(false);
  const [debriefScrollY, setDebriefScrollY] = useState(0);

  const navRef = useRef<{ screen: string; scenarioId: ScenarioId }>({
    screen: "WELCOME",
    scenarioId: "raise",
  });

  useEffect(() => {
    initTelemetry();
    try {
      const saved = window.sessionStorage.getItem(CHAR_STORAGE_KEY);
      if (saved === "aditi" || saved === "rohan") {
        setCharacter(saved);
      }
    } catch {
      // Ignore sessionStorage restrictions
    }
  }, []);

  const handleCallEndedRef = useRef<(res: CallResultPayload) => void>(() => {});

  const call = useCallSession({
    onCallEnded: (res) => handleCallEndedRef.current(res),
  });

  const { nav, navigate } = useNavStack(call.isLiveCall);
  navRef.current = { screen: nav.screen, scenarioId: nav.scenarioId };

  handleCallEndedRef.current = (res: CallResultPayload) => {
    setShowEndModal(false);
    const sid = navRef.current.scenarioId;
    setLastCallDurations((prev) => ({ ...prev, [sid]: res.durationSec }));
    const nextScreen = res.debriefEligible ? "RESULT" : "RESULT_SHORT";
    // Brief pause when hanging up while player is looking at CHAT_IN_CALL so "{Name} hung up" flashes
    if (navRef.current.screen === "CHAT_IN_CALL" && res.outcome === "they_hung_up") {
      setTimeout(() => {
        navigate({ screen: nextScreen, scenarioId: sid }, { replace: true });
      }, 900);
    } else {
      navigate({ screen: nextScreen, scenarioId: sid }, { replace: true });
    }
  };

  const handleWelcomeStart = useCallback(() => {
    if (character) {
      navigate({ screen: "HOME", scenarioId: nav.scenarioId });
    } else {
      navigate({ screen: "CHARACTER_PICK", scenarioId: nav.scenarioId });
    }
  }, [character, nav.scenarioId, navigate]);

  const handleSelectCharacter = useCallback(
    (chosen: CharacterId) => {
      const isSwitch = nav.screen === "CHARACTER_SWITCH";
      const changed = character !== null && character !== chosen;
      setCharacter(chosen);
      try {
        window.sessionStorage.setItem(CHAR_STORAGE_KEY, chosen);
      } catch {
        // Ignore
      }
      if (changed) {
        setReadChats(EMPTY_READ_CHATS);
        setLastCallDurations({});
      }
      trackEvent("character_selected", { character: chosen, is_switch: isSwitch });
      navigate({ screen: "HOME", scenarioId: nav.scenarioId });
    },
    [character, nav.scenarioId, nav.screen, navigate]
  );

  const handleOpenChat = useCallback(
    (scenarioId: ScenarioId) => {
      setReadChats((prev) => ({ ...prev, [scenarioId]: true }));
      navigate({ screen: "CHAT", scenarioId });
    },
    [navigate]
  );

  const handleStartCall = useCallback(
    (scenarioId: ScenarioId) => {
      const activeChar: CharacterId = character ?? "aditi";
      setDebriefScrollY(0);
      navigate({ screen: "CALL", scenarioId });
      void call.startCall(scenarioId, activeChar);
    },
    [call, character, navigate]
  );

  const handleSeeThoughts = useCallback(() => {
    setDebriefScrollY(0);
    if (call.debriefStatus === "ready" && call.debrief) {
      navigate({ screen: "DEBRIEF", scenarioId: nav.scenarioId });
    } else if (call.debriefStatus === "failed") {
      navigate({ screen: "WAIT_FAILED", scenarioId: nav.scenarioId });
    } else {
      navigate({ screen: "WAIT_REACT", scenarioId: nav.scenarioId });
    }
  }, [call.debrief, call.debriefStatus, nav.scenarioId, navigate]);

  const handleReplayFromOutcome = useCallback(() => {
    call.resetSession();
    setDebriefScrollY(0);
    navigate({ screen: "CHAT", scenarioId: nav.scenarioId });
  }, [call, nav.scenarioId, navigate]);

  const handleGoHome = useCallback(() => {
    call.resetSession();
    setDebriefScrollY(0);
    navigate({ screen: "HOME", scenarioId: nav.scenarioId });
  }, [call, nav.scenarioId, navigate]);

  const handleOpenSingleTrick = useCallback(
    (trickId: TrickId, scrollY: number) => {
      setDebriefScrollY(scrollY);
      navigate({ screen: "TRICK_SINGLE", scenarioId: nav.scenarioId, trickId });
    },
    [nav.scenarioId, navigate]
  );

  if (nav.screen === "WELCOME") {
    return <WelcomeScreen onStart={handleWelcomeStart} />;
  }

  return (
    <div className="app-stage">
      <div className="phone-shell">
        {(nav.screen === "CHARACTER_PICK" || nav.screen === "CHARACTER_SWITCH") && (
          <CharacterPickScreen
            mode={nav.screen === "CHARACTER_SWITCH" ? "switch" : "pick"}
            currentCharacter={character}
            onSelect={handleSelectCharacter}
            onBack={() => navigate({ screen: "HOME", scenarioId: nav.scenarioId })}
          />
        )}

        {nav.screen === "HOME" && (
          <HomeInboxScreen
            character={character ?? "aditi"}
            readChats={readChats}
            onOpenTricks={() => navigate({ screen: "TRICKS_CAROUSEL", scenarioId: nav.scenarioId })}
            onOpenChat={handleOpenChat}
            onSwitchCharacter={() =>
              navigate({ screen: "CHARACTER_SWITCH", scenarioId: nav.scenarioId })
            }
          />
        )}

        {nav.screen === "TRICKS_CAROUSEL" && (
          <TricksScreen
            mode="carousel"
            onDone={() => navigate({ screen: "HOME", scenarioId: nav.scenarioId })}
          />
        )}

        {nav.screen === "TRICK_SINGLE" && (
          <TricksScreen
            mode="single"
            singleTrickId={nav.trickId}
            onDone={() => navigate({ screen: "DEBRIEF", scenarioId: nav.scenarioId })}
          />
        )}

        {(nav.screen === "CHAT" || nav.screen === "CHAT_IN_CALL") && (
          <ChatScreen
            scenarioId={nav.scenarioId}
            inCall={nav.screen === "CHAT_IN_CALL"}
            elapsedSec={call.elapsedSec}
            lastCallDurationSec={lastCallDurations[nav.scenarioId] ?? null}
            hangupBanner={call.hangupBanner}
            onBack={() => navigate({ screen: "HOME", scenarioId: nav.scenarioId })}
            onStartCall={() => handleStartCall(nav.scenarioId)}
            onReturnToCall={() => navigate({ screen: "CALL", scenarioId: nav.scenarioId })}
            onRequestEndCall={() => setShowEndModal(true)}
          />
        )}

        {nav.screen === "CALL" && (
          <CallScreen
            scenarioId={nav.scenarioId}
            status={call.status}
            statusText={call.statusText}
            elapsedSec={call.elapsedSec}
            onOpenChat={() => navigate({ screen: "CHAT_IN_CALL", scenarioId: nav.scenarioId })}
            onRequestEndCall={() => setShowEndModal(true)}
            onCallAgain={() => handleStartCall(nav.scenarioId)}
            onGoHome={handleGoHome}
          />
        )}

        {(nav.screen === "RESULT" || nav.screen === "RESULT_SHORT") && call.result && (
          <ResultScreen
            scenarioId={nav.scenarioId}
            result={call.result}
            shortCall={nav.screen === "RESULT_SHORT"}
            onSeeThoughts={handleSeeThoughts}
            onTryAgain={handleReplayFromOutcome}
            onGoHome={handleGoHome}
          />
        )}

        {nav.screen === "WAIT_REACT" && call.result && (
          <WaitReactScreen
            scenarioId={nav.scenarioId}
            result={call.result}
            debriefStatus={call.debriefStatus}
            onReadyToOpenDebrief={() =>
              navigate({ screen: "DEBRIEF", scenarioId: nav.scenarioId }, { replace: true })
            }
            onDebriefFailed={() =>
              navigate({ screen: "WAIT_FAILED", scenarioId: nav.scenarioId }, { replace: true })
            }
          />
        )}

        {nav.screen === "WAIT_FAILED" && call.result && (
          <WaitFailedScreen
            scenarioId={nav.scenarioId}
            result={call.result}
            onPlayAgain={handleReplayFromOutcome}
            onGoHome={handleGoHome}
          />
        )}

        {nav.screen === "DEBRIEF" && call.result && call.debrief && (
          <DebriefScreen
            scenarioId={nav.scenarioId}
            sessionId={call.sessionId}
            result={call.result}
            debrief={call.debrief}
            initialScrollY={debriefScrollY}
            onOpenTrick={handleOpenSingleTrick}
            onReplay={handleReplayFromOutcome}
            onGoHome={handleGoHome}
          />
        )}

        <EndCallConfirmModal
          open={showEndModal}
          onKeepTalking={() => setShowEndModal(false)}
          onConfirmEnd={() => {
            setShowEndModal(false);
            void call.confirmEndCall();
          }}
        />
      </div>
    </div>
  );
}
