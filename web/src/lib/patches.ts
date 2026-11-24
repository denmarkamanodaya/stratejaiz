/** Patches newest first, compared as numbers ("16.17" after "16.9"). */
export const newestFirst = (ps: readonly string[]): string[] => [...ps].sort((a, b) => {
  const [a1 = 0, a2 = 0] = a.split(".").map(Number);
  const [b1 = 0, b2 = 0] = b.split(".").map(Number);
  return b1 - a1 || b2 - a2;
});
