import React from "react";

export function PhoneIcon({
  size = 22,
  color = "currentColor",
  rotated = false,
}: {
  size?: number;
  color?: string;
  rotated?: boolean;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={color}
      aria-hidden="true"
      style={rotated ? { transform: "rotate(135deg)" } : undefined}
    >
      <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
    </svg>
  );
}

export function BackChevronIcon({ size = 24, color = "#F2F2F0" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M15 6l-6 6 6 6"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
    </svg>
  );
}

export function RightChevronIcon({ size = 18, color = "#A6A6A2" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M9 6l6 6-6 6"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
    </svg>
  );
}

export function LightbulbIcon({ size = 20, color = "#A9C8FF" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M9 18h6M10 21h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-.6.5-.9 1-.9 1.5h-5.2c0-.5-.3-1-.9-1.5z"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
    </svg>
  );
}

export function GoalPinIcon({ size = 18, color = "#A9C8FF" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M9 3h6l-1 7 4 4H6l4-4-1-7zM12 14v7"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
    </svg>
  );
}

export function ChatBubbleIcon({ size = 26, color = "currentColor" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 5h16v11H11l-4 4v-4H4z"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
    </svg>
  );
}

export function SpeakerIcon({
  size = 20,
  color = "currentColor",
  muted = false,
}: {
  size?: number;
  color?: string;
  muted?: boolean;
}) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 9h4l5-4v14l-5-4H4z"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="square"
      />
      {muted ? (
        <path
          d="M17 9l4 6M21 9l-4 6"
          stroke={color}
          strokeWidth="1.75"
          strokeLinecap="square"
        />
      ) : (
        <path
          d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"
          stroke={color}
          strokeWidth="1.75"
          strokeLinecap="square"
        />
      )}
    </svg>
  );
}

export function ThoughtArrowIcon({ color = "#8F8F8A" }: { color?: string }) {
  return (
    <svg
      width={20}
      height={22}
      viewBox="0 0 20 22"
      fill="none"
      aria-hidden="true"
      style={{ flexShrink: 0, marginTop: 2 }}
    >
      <path d="M3 0v13h13M11 8l5 5-5 5" stroke={color} strokeWidth="2" />
    </svg>
  );
}

export function CheckIcon({ size = 16, color = "#0A0A0A" }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <path d="M4.5 10.5l3.5 3.5 7.5-8" stroke={color} strokeWidth="2.4" strokeLinecap="square" />
    </svg>
  );
}
