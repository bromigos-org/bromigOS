// How much longer the suite waits in CI. A shared machine drew the holograms at half the speed and slower on December 25,
// and tests that need 30 to 38 s on GitHub's ran into their minute. Every limit is multiplied by this, so none is left behind.
export const PATIENCE = process.env.CI ? 3 : 1;
