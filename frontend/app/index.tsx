import { Redirect } from "expo-router";

/**
 * PART 1 — Multi-save entry flow.
 * Always lands on the pre-game world bootstrap screen, then Save Select. The user picks a slot to load
 * an existing career or create a new one.
 *
 * Using <Redirect> instead of router.replace() in useEffect — the imperative
 * router is not ready on the very first render, which causes the
 * "navigate before mounting the Root Layout" warning.
 */
export default function Index() {
  return <Redirect href="/bootstrap" />;
}
