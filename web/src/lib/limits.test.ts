import { describe, expect, it } from "vitest";
import { limitedGroup, retryMoment, tryAgainAt } from "./limits";

const at = (hour: number, minute: number, second = 0) => new Date(2027, 0, 5, hour, minute, second).getTime();
const plain = (text: string) => text.replace(/\s/g, " ");

describe("tryAgainAt", () => {
  it("never names a time that is too early", () => {
    expect(plain(tryAgainAt(at(15, 44, 1)))).toBe("Try again at 3:45 PM.");
    expect(plain(tryAgainAt(at(15, 45)))).toBe("Try again at 3:45 PM.");
    expect(plain(tryAgainAt(at(23, 59, 30)))).toBe("Try again at 12:00 AM.");
  });

  it("counts from the student's own clock", () => {
    expect(retryMoment(90, 1000)).toBe(91_000);
    expect(retryMoment(null)).toBeNull();
    expect(retryMoment(undefined)).toBeNull();
  });
});

describe("limitedGroup", () => {
  const school = (name: string, retryAt: number | null) => ({ name, message: `${name} message`, retryAt });

  it("waits for the last school", () => {
    const group = limitedGroup([school("A", null), school("B", 200), school("C", 100)]);
    expect(group).toMatchObject({ names: "B and C", message: "B message", retryAt: 200 });
    expect(limitedGroup([school("A", null)])).toBeNull();
  });
});
