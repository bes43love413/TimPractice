function messageText(value) {
  return (Array.isArray(value) ? value : [value])
    .filter(item => typeof item === "string" && item.trim()).join(" ");
}

function fieldText(fields, labels) {
  if (!fields || typeof fields !== "object" || Array.isArray(fields)) return "";
  return Object.entries(fields).map(([field, value]) => {
    const message = messageText(value);
    if (!message) return "";
    if (field === "non_field_errors" || field === "detail") return message;
    const label = Object.hasOwn(labels, field) ? labels[field] : field;
    return label + ": " + message;
  }).filter(Boolean).join(" ");
}

export function apiErrorMessage(data, fallback, labels = {}) {
  const fields = fieldText(data?.errors, labels);
  if (fields) return fields;
  const detail = messageText(data?.detail);
  if (detail) return detail;
  // Older backends returned field messages directly, without an errors map.
  if (data && typeof data === "object" && !Array.isArray(data)) {
    const legacy = Object.fromEntries(Object.entries(data)
      .filter(([name]) => !["code", "detail", "errors"].includes(name)));
    return fieldText(legacy, labels) || fallback;
  }
  return fallback;
}
