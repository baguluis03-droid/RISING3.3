import { Redirect } from "expo-router";

/**
 * Backward-compatible route only.
 * The public live-circuit surface was merged into Trabalho & Shows so players
 * do not see two competing early-career hubs.
 */
export default function LiveCircuitRedirect() {
  return <Redirect href="/work?tab=showcases" />;
}
