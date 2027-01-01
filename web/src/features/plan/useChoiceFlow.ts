"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PlanData } from "@/lib/plan-model";
import { describeChange, followingChoice, openChoices } from "./choice-steps";
import { buildCourseList, type Choice } from "./course-list";
import { clearSelection, selectOption, type Selections } from "./selections";

type LastAction = { message: string; undo: { selections: Selections; choiceId: string } | null };

/** Making, changing and undoing choices, and which one is open. Saving belongs to the caller. */
export function useChoiceFlow(plan: PlanData, selections: Selections, save: (next: Selections) => void) {
  const list = useMemo(() => buildCourseList(plan, selections), [plan, selections]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [last, setLast] = useState<LastAction | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const afterRender = useRef<{ focus: string; show: string } | null>(null);

  useEffect(() => {
    const move = afterRender.current;
    if (!move) return;
    afterRender.current = null;
    const find = (id: string) => root.current?.querySelector<HTMLElement>(`[data-choice="${id}"]`);
    find(move.focus)?.focus({ preventScroll: true });
    // The picked row can move to another subject, so follow the next decision instead.
    find(move.show)?.closest("li")?.scrollIntoView({ block: "nearest" });
  });

  const apply = useCallback(
    (choice: Choice, next: Selections, picked: Choice["options"][number] | null) => {
      const after = buildCourseList(plan, next);
      const following = picked && followingChoice(list, after, choice);
      afterRender.current = { focus: choice.id, show: following ?? choice.id };
      setLast({
        message: describeChange(list, after, choice, picked),
        undo: { selections, choiceId: choice.id },
      });
      setOpenId(following);
      save(next);
    },
    [list, plan, save, selections],
  );

  const clear = useCallback(
    (choice: Choice) => apply(choice, clearSelection(selections, choice.card), null),
    [apply, selections],
  );

  const pick = useCallback(
    (choice: Choice, index: number) => {
      if (choice.selected === index) clear(choice);
      else apply(choice, selectOption(selections, choice.card, index), choice.options[index]);
    },
    [apply, clear, selections],
  );

  const undo = useCallback(() => {
    if (!last?.undo) return;
    const { selections: previous, choiceId } = last.undo;
    afterRender.current = { focus: choiceId, show: choiceId };
    save(previous);
    setOpenId(null);
    setLast({ message: "Undone.", undo: null });
  }, [last, save]);

  const toggle = useCallback((id: string) => setOpenId((current) => (current === id ? null : id)), []);

  const close = useCallback((id: string) => {
    afterRender.current = { focus: id, show: id };
    setOpenId(null);
  }, []);

  const openNext = useCallback(() => {
    const queue = openChoices(list);
    const next = queue[(queue.indexOf(openId ?? "") + 1) % queue.length];
    if (!next) return;
    afterRender.current = { focus: next, show: next };
    setOpenId(next);
  }, [list, openId]);

  const reset = useCallback(() => {
    setOpenId(null);
    setLast(null);
  }, []);

  return {
    list, root, openId, message: last?.message ?? "", canUndo: Boolean(last?.undo),
    pick, clear, undo, toggle, close, openNext, reset,
  };
}

export type ChoiceFlow = ReturnType<typeof useChoiceFlow>;
