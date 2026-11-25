interface Props {
  questions: string[];
  onPick: (question: string) => void;
}

export function Suggestions({ questions, onPick }: Props) {
  return (
    <div className="welcome">
      <p className="mute">Ask about your orders, stock, invoices or tickets.{questions.length > 0 && " Try one of these:"}</p>
      <div className="chips">
        {questions.map((q) => (
          <button key={q} type="button" className="chip" onClick={() => onPick(q)}>
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
