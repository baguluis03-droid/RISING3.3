import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

type Props = {
  children: ReactNode;
};

const PORTAL_ID = "festival-negotiation-portal-host";

/**
 * Places the negotiation surface directly under document.body.
 *
 * React Native Web's app root can create its own stacking context. A fixed
 * overlay rendered inside that root may look correct while still sitting below
 * an invisible full-screen application layer, which causes Playwright and real
 * pointer input to hit the page instead of the negotiation controls.
 */
export default function FestivalNegotiationPortal({ children }: Props) {
  const [host, setHost] = useState<HTMLDivElement | null>(null);

  useEffect(() => {
    // Remove only stale hosts left by Fast Refresh or an interrupted unmount.
    document.querySelectorAll<HTMLDivElement>(`#${PORTAL_ID}`).forEach((node) => node.remove());

    const node = document.createElement("div");
    node.id = PORTAL_ID;
    node.setAttribute("data-testid", PORTAL_ID);
    node.setAttribute("data-rising-portal", "festival-negotiation");
    Object.assign(node.style, {
      position: "fixed",
      inset: "0",
      width: "100vw",
      height: "100dvh",
      minHeight: "100vh",
      zIndex: "2147483647",
      pointerEvents: "auto",
      touchAction: "none",
      isolation: "isolate",
      overflow: "hidden",
      boxSizing: "border-box",
      padding: "8px",
      background: "rgba(0, 0, 0, 0.72)",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
    });

    const previousBodyOverflow = document.body.style.overflow;
    const previousHtmlOverflow = document.documentElement.style.overflow;
    const previousBodyOverscroll = document.body.style.overscrollBehavior;

    document.body.appendChild(node);
    document.body.style.overflow = "hidden";
    document.documentElement.style.overflow = "hidden";
    document.body.style.overscrollBehavior = "none";
    setHost(node);

    return () => {
      setHost(null);
      node.remove();
      document.body.style.overflow = previousBodyOverflow;
      document.documentElement.style.overflow = previousHtmlOverflow;
      document.body.style.overscrollBehavior = previousBodyOverscroll;
    };
  }, []);

  return host ? createPortal(children, host) : null;
}
