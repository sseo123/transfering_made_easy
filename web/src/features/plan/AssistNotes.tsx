import { ListGroup } from "./ListGroup";
import type { AgreementNote } from "./notes";

export const noteId = (index: number) => `note-${index + 1}`;

/** ASSIST's small print, numbered to match the markers in the list. */
export function AssistNotes({ notes, names }: { notes: AgreementNote[]; names: Record<string, string> }) {
  if (!notes.length) return null;
  return (
    <ListGroup title="Notes from ASSIST">
      {notes.map((note, index) => (
        <li key={index} id={noteId(index)} className="flex scroll-mt-32 gap-3 px-4 py-2.5 text-sm sm:px-5 print:break-inside-avoid">
          <span className="text-neutral-600">{index + 1}</span>
          <p>
            <span className="font-semibold">{note.codes.join(" and ")}</span>{" "}
            <span className="text-neutral-600">
              {names[note.tag]}: {note.text}
            </span>
          </p>
        </li>
      ))}
    </ListGroup>
  );
}
