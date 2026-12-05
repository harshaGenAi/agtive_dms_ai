interface Props {
  questions: string[];
  onPick: (question: string) => void;
  /** The user's saved favourite questions, shown first. */
  favourites?: string[];
  onRemoveFavourite?: (question: string) => void;
}

export function Suggestions({ questions, onPick, favourites = [], onRemoveFavourite }: Props) {
  return (
    <div className="welcome">
      <p className="mute">Ask about your orders, stock, invoices or tickets.{questions.length > 0 && " Try one of these:"}</p>
      {favourites.length > 0 && (
        <div className="chips favourites" role="group" aria-label="Favourite questions">
          {favourites.map((q) => (
            <span key={q} className="fav-chip">
              <button type="button" className="chip" onClick={() => onPick(q)}>
                {q}
              </button>
              {onRemoveFavourite && (
                <button type="button" className="icon" onClick={() => onRemoveFavourite(q)} aria-label={`Remove favourite: ${q}`} title="Remove from favourites">
                  ×
                </button>
              )}
            </span>
          ))}
        </div>
      )}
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
