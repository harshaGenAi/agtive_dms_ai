interface Props {
  questions: string[];
  onPick: (question: string) => void;
}

/** The assistant's suggested next questions, shown above the message box. Tapping one asks it. */
export function FollowUps({ questions, onPick }: Props) {
  if (questions.length === 0) return null;
  return (
    <div className="followups" role="group" aria-label="Suggested follow-up questions">
      {questions.map((q) => (
        <button key={q} type="button" className="chip" onClick={() => onPick(q)}>
          {q}
        </button>
      ))}
    </div>
  );
}
