import React from "react";
import {APPLICATION_STAGES, countApplications, getApplicationJourney} from "./applicationWorkspace.js";
import "./application-workspace.css";

export function ApplicationOverview({rows, selected, onSelect, title, disabled=false}) {
  const {total, counts} = countApplications(rows);
  return <section className="aw-overview" aria-label={title}>
    <div className="aw-overview-head">
      <div><h2>{title}</h2><p>Выберите нужный статус или посмотрите весь список.</p></div>
      <button type="button" className="aw-all" disabled={disabled} aria-pressed={selected === ""} onClick={() => onSelect("")}>
        Все заявки <span>{total}</span>
      </button>
    </div>
    <div className="aw-metrics" role="group" aria-label="Быстрые фильтры по статусу">
      {APPLICATION_STAGES.map(({value, summary}) =>
        <button key={value} type="button" className={`aw-metric aw-metric--${value}`}
          disabled={disabled} aria-pressed={selected === value} onClick={() => onSelect(selected === value ? "" : value)}>
          <span className="aw-metric-label"><i aria-hidden="true"/>{summary}</span>
          <strong>{counts[value]}</strong>
        </button>
      )}
    </div>
  </section>;
}

export function ApplicationJourney({status}) {
  const journey = getApplicationJourney(status);
  if (!journey) return null;
  return <div className="aw-journey">
    <ol aria-label="Этапы по текущему статусу заявки">
      {journey.steps.map((name, i) => {
        const done = journey.current === null || i < journey.current;
        const current = i === journey.current;
        return <li key={i} className={done ? "is-done" : current ? "is-current" : "is-next"}
          aria-current={current ? "step" : undefined}>
          <span className="aw-step-mark" aria-hidden="true">{done ? "✓" : i + 1}</span>
          <span><span className="aw-sr">{done ? "Завершено: " : current ? "Текущий этап: " : "Следующий этап: "}</span>{name}</span>
        </li>;
      })}
    </ol>
    <p className="aw-next-step">{journey.next} {status === "completed" &&
      <a href="#reviews">Перейти к анкетам →</a>}</p>
  </div>;
}
