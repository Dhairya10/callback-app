"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BUILT_IN_PEOPLE,
  customToPerson,
  type CustomCharacter,
  type Person,
  type PlayerProfile,
} from "@/lib/characters";
import { loadProfile, saveProfile } from "@/lib/storage";
import { initTelemetry, trackEvent } from "@/lib/telemetry";
import { useCallSession } from "@/hooks/useCallSession";
import { useCreateSession } from "@/hooks/useCreateSession";
import { useCustomCharacters } from "@/hooks/useCustomCharacters";
import { useNavStack, type NavState } from "@/hooks/useNavStack";
import { CallScreen } from "@/components/CallScreen";
import { CountdownScreen, type PanelRect } from "@/components/CountdownScreen";
import { CharacterEditScreen, CharacterTextScreen, CreateCallScreen } from "@/components/CreateCharacterScreens";
import { HomeScreen } from "@/components/HomeScreen";
import { DebriefScreen, ResultScreen, WaitFailedScreen, WaitReactScreen } from "@/components/OutcomeFlow";
import { ProfileAvatarScreen, ProfileEditScreen, ProfileNameScreen } from "@/components/ProfileScreens";
import { TricksScreen } from "@/components/TricksScreen";
import { WelcomeScreen } from "@/components/WelcomeScreen";

const EMPTY_PROFILE: PlayerProfile = { name: "", gender: "none" };

export default function CallbackApp() {
  const [profile, setProfile] = useState<PlayerProfile | null>(null);
  const [typedName, setTypedName] = useState("");
  const [askingEnd, setAskingEnd] = useState(false);
  const [debriefScrollY, setDebriefScrollY] = useState(0);
  const countdownFromRef = useRef<PanelRect | null>(null);
  const callNoRef = useRef(0);
  const editBackRef = useRef<(() => boolean) | null>(null);

  const saved = useCustomCharacters();
  const player = profile ?? EMPTY_PROFILE;

  useKeyboardAwareHeight();
  useEffect(() => {
    initTelemetry();
    setProfile(loadProfile());
  }, []);

  const findPerson = useCallback(
    (id: string | undefined): Person | null => {
      const custom = saved.characters.find((c) => c.id === id);
      return custom ? customToPerson(custom) : BUILT_IN_PEOPLE.find((p) => p.id === id) ?? null;
    },
    [saved.characters]
  );

  // The two sessions finish on their own, and need the navigation that is set up below.
  const onResultRef = useRef<() => void>(() => {});
  const onCreatedRef = useRef<(c: CustomCharacter | null) => void>(() => {});
  const call = useCallSession({ onResult: () => onResultRef.current() });
  const create = useCreateSession({ onDone: (c) => onCreatedRef.current(c) });

  const endCreate = () => {
    if (!create.end()) goHome();
  };

  /** The phone's Back button. True if this screen dealt with it. */
  const handleBack = (current: NavState): boolean => {
    switch (current.screen) {
      case "CALL":
        if (call.status === "live") {
          setAskingEnd((open) => !open);
          return true;
        }
        if (call.status === "ending") return true;
        call.reset();
        return false;
      case "CREATE_CALL":
        if (create.status === "live" || create.status === "writing") {
          create.end();
          return true;
        }
        create.reset();
        return false;
      case "CREATE_EDIT":
        return editBackRef.current?.() ?? false;
      default:
        return false;
    }
  };

  /** Whether Back can land on an older screen, or should go Home instead. */
  const canShow = (target: NavState): boolean => {
    switch (target.screen) {
      case "CREATE_CALL":
      case "COUNTDOWN":
      case "CALL":
        return false;
      case "CREATE_REVIEW":
      case "CREATE_DETAILS":
      case "CREATE_EDIT":
        return findPerson(target.personId)?.custom != null;
      case "RESULT":
        return target.callNo === callNoRef.current && call.result !== null && findPerson(target.personId) !== null;
      case "WAIT_REACT":
      case "WAIT_FAILED":
      case "DEBRIEF":
      case "TRICK_SINGLE":
        return target.callNo === callNoRef.current && call.debriefStatus !== "idle" && findPerson(target.personId) !== null;
      default:
        return true;
    }
  };

  const { nav, navigate, back, goHome } = useNavStack({ onBack: handleBack, canShow });
  const person = findPerson(nav.personId);
  const here = { personId: nav.personId, callNo: nav.callNo };

  onResultRef.current = () => {
    setAskingEnd(false);
    setDebriefScrollY(0);
    navigate({ screen: "RESULT", ...here }, { replace: true });
  };

  onCreatedRef.current = (character) => {
    if (!character) {
      goHome();
      return;
    }
    saved.add(character);
    navigate({ screen: "CREATE_REVIEW", personId: character.id }, { replace: true });
  };

  // An update that failed earlier is tried again when the character is opened.
  const openedId = nav.screen === "CREATE_DETAILS" || nav.screen === "CREATE_REVIEW" ? nav.personId : undefined;
  const { updateSheet } = saved;
  useEffect(() => {
    if (openedId) void updateSheet(openedId);
  }, [openedId, updateSheet]);

  useEffect(() => {
    if (nav.screen !== "DEBRIEF") window.scrollTo(0, 0);
  }, [nav.screen]);

  const updateProfile = (next: PlayerProfile) => {
    setProfile(next);
    saveProfile(next);
  };

  const startCountdown = (id: string, panel?: HTMLElement) => {
    const box = panel?.getBoundingClientRect();
    countdownFromRef.current = box ? { top: box.top, left: box.left, width: box.width, height: box.height } : null;
    call.prepareSound();
    void updateSheet(id); // a head start, if this character's text was edited
    navigate({ screen: "COUNTDOWN", personId: id });
  };

  const startCall = (p: Person) => {
    callNoRef.current += 1;
    setAskingEnd(false);
    navigate({ screen: "CALL", personId: p.id, callNo: callNoRef.current }, { replace: true });
    void call.startCall(p, player, p.custom ? () => saved.latestForCall(p.id) : undefined);
  };

  const leaveCall = () => {
    call.reset();
    goHome();
  };

  const startCreate = () => {
    void create.start(player, [...new Set(saved.characters.map((c) => c.faceId))]);
  };

  const { screen } = nav;

  if (screen === "WELCOME") {
    return <WelcomeScreen onStart={() => navigate({ screen: profile ? "HOME" : "PROFILE_NAME" })} />;
  }

  return (
    <div className="app-stage">
      <div className="phone-shell">
        {screen === "PROFILE_NAME" && (
          <ProfileNameScreen
            initialName={typedName}
            onBack={back}
            onContinue={(name) => {
              setTypedName(name);
              navigate({ screen: "PROFILE_AVATAR" });
            }}
          />
        )}

        {screen === "PROFILE_AVATAR" && (
          <ProfileAvatarScreen
            name={typedName}
            onBack={back}
            onPick={(gender) => {
              updateProfile({ name: typedName, gender });
              trackEvent("profile_created", { gender });
              navigate({ screen: "HOME" });
            }}
          />
        )}

        {screen === "PROFILE_EDIT" && (
          <ProfileEditScreen
            profile={player}
            onBack={back}
            onSave={(next) => {
              updateProfile(next);
              back();
            }}
          />
        )}

        {screen === "HOME" && (
          <HomeScreen
            profile={player}
            characters={saved.characters}
            onOpenProfile={() => navigate({ screen: "PROFILE_EDIT" })}
            onCall={(p, panel) => startCountdown(p.id, panel)}
            onOpenDetails={(id) => navigate({ screen: "CREATE_DETAILS", personId: id })}
            onCreate={() => {
              navigate({ screen: "CREATE_CALL" });
              startCreate();
            }}
            onOpenTricks={() => navigate({ screen: "TRICKS_CAROUSEL" })}
          />
        )}

        {screen === "TRICKS_CAROUSEL" && <TricksScreen mode="carousel" onDone={back} />}

        {screen === "TRICK_SINGLE" && <TricksScreen mode="single" singleTrickId={nav.trickId} onDone={back} />}

        {screen === "CREATE_CALL" && (
          <CreateCallScreen
            status={create.status}
            line={create.line}
            message={create.message}
            getLevel={create.getLevel}
            onEnd={endCreate}
            onTryAgain={() => (create.status === "unwritten" ? void create.tryAgain() : startCreate())}
            onGoHome={() => {
              create.reset();
              goHome();
            }}
          />
        )}

        {(screen === "CREATE_REVIEW" || screen === "CREATE_DETAILS") && person?.custom && (
          <CharacterTextScreen
            character={person.custom}
            review={screen === "CREATE_REVIEW"}
            onBack={goHome}
            onEdit={() => navigate({ screen: "CREATE_EDIT", personId: person.id })}
            onCall={() => startCountdown(person.id)}
            onSaveForLater={goHome}
          />
        )}

        {screen === "CREATE_EDIT" && person?.custom && (
          <CharacterEditScreen
            character={person.custom}
            backRef={editBackRef}
            onCancel={back}
            onSave={(edit) => {
              saved.saveEdit(person.id, edit);
              back();
            }}
            onDelete={() => {
              goHome();
              saved.remove(person.id);
            }}
          />
        )}

        {screen === "COUNTDOWN" && person && (
          <CountdownScreen
            person={person}
            from={countdownFromRef.current}
            onDone={() => startCall(person)}
            onCancel={back}
          />
        )}

        {screen === "CALL" && person && (
          <CallScreen
            person={person}
            status={call.status}
            message={call.message}
            elapsedSec={call.elapsedSec}
            face={call.face}
            asking={askingEnd}
            onEnd={() => (call.status === "live" ? setAskingEnd(true) : leaveCall())}
            onKeepTalking={() => setAskingEnd(false)}
            onConfirmEnd={() => {
              setAskingEnd(false);
              void call.endCall();
            }}
            onCallAgain={() => startCountdown(person.id)}
            onGoHome={leaveCall}
          />
        )}

        {screen === "RESULT" && person && call.result && (
          <ResultScreen
            person={person}
            result={call.result}
            onSeeThoughts={() =>
              navigate({
                screen:
                  call.debriefStatus === "ready"
                    ? "DEBRIEF"
                    : call.debriefStatus === "failed"
                      ? "WAIT_FAILED"
                      : "WAIT_REACT",
                ...here,
              })
            }
            onCallAgain={() => startCountdown(person.id)}
            onGoHome={leaveCall}
          />
        )}

        {screen === "WAIT_REACT" && person && call.result && (
          <WaitReactScreen
            person={person}
            result={call.result}
            debrief={call.debrief}
            debriefStatus={call.debriefStatus}
            onReady={() => navigate({ screen: "DEBRIEF", ...here }, { replace: true })}
            onFailed={() => navigate({ screen: "WAIT_FAILED", ...here }, { replace: true })}
          />
        )}

        {screen === "WAIT_FAILED" && person && call.result && (
          <WaitFailedScreen
            person={person}
            result={call.result}
            onCallAgain={() => startCountdown(person.id)}
            onGoHome={leaveCall}
          />
        )}

        {screen === "DEBRIEF" && person && call.result && call.debrief && (
          <DebriefScreen
            person={person}
            sessionId={call.sessionId}
            result={call.result}
            debrief={call.debrief}
            initialScrollY={debriefScrollY}
            onOpenTrick={(trickId, scrollY) => {
              setDebriefScrollY(scrollY);
              navigate({ screen: "TRICK_SINGLE", trickId, ...here });
            }}
            onOpenDetails={() => {
              setDebriefScrollY(window.scrollY);
              navigate({ screen: "CREATE_DETAILS", personId: person.id });
            }}
            onCallAgain={() => startCountdown(person.id)}
            onGoHome={leaveCall}
          />
        )}
      </div>
    </div>
  );
}

/** Keeps full-height screens above the phone's keyboard, so Continue stays in view. */
function useKeyboardAwareHeight() {
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const update = () => {
      document.documentElement.style.setProperty("--app-h", `${Math.round(viewport.height * viewport.scale)}px`);
    };
    update();
    viewport.addEventListener("resize", update);
    return () => viewport.removeEventListener("resize", update);
  }, []);
}
