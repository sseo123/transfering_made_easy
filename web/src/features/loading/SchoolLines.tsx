import styles from "./loading.module.css";
import { STATE_WORDS, type LoadingSchool } from "./loading-schools";

/** Across, the drawing is 0 to 100 and stretches to fit. Down, the lines meet at MEET and end at END. */
const MEET = 100;
const END = 128;

const columnCenter = (index: number, count: number) => ((index + 0.5) / count) * 100;

function linePath(index: number, count: number) {
  const x = columnCenter(index, count);
  return `M ${x} 0 C ${x} ${MEET * 0.6}, 50 ${MEET * 0.45}, 50 ${MEET}`;
}

/** Many lines that become one: each school's line shows its own download. */
export function SchoolLines({ schools, merging }: { schools: LoadingSchool[]; merging: boolean }) {
  const count = schools.length;
  return (
    <div className={`w-full ${merging ? styles.merging : ""}`}>
      <ul className="grid items-end" style={{ gridTemplateColumns: `repeat(${count}, minmax(0, 1fr))` }}>
        {schools.map((school, index) => (
          <li
            key={school.target.university_id}
            data-state={school.state}
            className={`${styles.name} px-1 pb-3 text-center`}
            style={{ "--to-center": `${((count - 1) / 2 - index) * 100}%` } as React.CSSProperties}
          >
            <span className="block break-words text-xs font-medium leading-4 sm:text-sm sm:leading-5">{school.name}</span>
            <span className="mt-0.5 block text-[11px] text-neutral-600">{STATE_WORDS[school.state]}</span>
          </li>
        ))}
      </ul>
      <svg aria-hidden viewBox={`0 0 100 ${END}`} preserveAspectRatio="none" className={`${styles.lines} h-56 w-full sm:h-72`}>
        {schools.map((school, index) => {
          const path = linePath(index, count);
          return (
            <g key={school.target.university_id} data-state={school.state}>
              <path d={path} className={styles.track} />
              <path d={path} className={styles.progress} />
            </g>
          );
        })}
        <g data-state={schools.every(({ state }) => state === "ready") ? "ready" : "waiting"}>
          <path d={`M 50 ${MEET} V ${END}`} className={styles.track} />
          <path d={`M 50 ${MEET} V ${END}`} className={styles.progress} />
        </g>
      </svg>
    </div>
  );
}
