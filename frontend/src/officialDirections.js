const rows = [
  ["05.03.04", "Гидрометеорология"],
  ["05.03.06", "Экология и природопользование"],
  ["06.03.01", "Биология"],
  ["08.03.01", "Строительство"],
  ["09.03.02", "Информационные системы и технологии"],
  ["09.03.03", "Прикладная информатика"],
  ["13.03.01", "Теплоэнергетика и теплотехника"],
  ["13.03.02", "Электроэнергетика и электротехника"],
  ["19.03.01", "Биотехнология"],
  ["19.03.02", "Продукты питания из растительного сырья"],
  ["19.03.03", "Продукты питания животного происхождения"],
  ["20.03.01", "Техносферная безопасность"],
  ["20.03.02", "Природообустройство и водопользование"],
  ["21.03.02", "Землеустройство и кадастры"],
  ["23.03.01", "Технология транспортных процессов"],
  ["23.03.03", "Эксплуатация транспортно-технологических машин и комплексов"],
  ["35.03.01", "Лесное дело"],
  ["35.03.03", "Агрохимия и агропочвоведение"],
  ["35.03.04", "Агрономия"],
  ["35.03.05", "Садоводство"],
  ["35.03.06", "Агроинженерия"],
  ["35.03.07", "Технология производства и переработки сельскохозяйственной продукции"],
  ["35.03.10", "Ландшафтная архитектура"],
  ["35.03.11", "Гидромелиорация"],
  ["36.03.01", "Ветеринарно-санитарная экспертиза"],
  ["36.03.02", "Зоотехния"],
  ["38.03.01", "Экономика"],
  ["38.03.02", "Менеджмент"],
  ["42.03.01", "Реклама и связи с общественностью"],
  ["44.03.04", "Профессиональное обучение (по отраслям)"],
  ["23.05.01", "Наземные транспортно-технологические средства"],
  ["36.05.01", "Ветеринария"],
  ["38.05.01", "Экономическая безопасность"],
];

// Official admission plan for the 2026/27 academic year, directions (not profiles).
// https://www.timacad.ru/uploads/files/20260120/1768926473_kcp_bak-2026.pdf
export const officialDirections = Object.freeze(rows.map(([code, name]) => Object.freeze({code, name})));

// Only the explicitly known catalogue topics have official parent directions.
// Keep this correspondence aligned with backend/catalog/direction_matching.py.
const key = value => String(value??"").normalize("NFC").trim().replace(/\s+/gu," ").toLocaleLowerCase("ru").replaceAll("ё","е");
const canonicalNames = new Map(officialDirections.map(({name})=>[key(name),name]));
const topicParents = new Map([
  ["Защита растений","Агрономия"],
  ["Защита растений и фитосанитарный контроль","Агрономия"],
  ["Селекция и семеноводство","Агрономия"],
  ["Селекция и генетика сельскохозяйственных культур","Агрономия"],
  ["Овощеводство","Садоводство"],
  ["Производство продукции овощных и лекарственных растений","Садоводство"],
].map(([topic,parent])=>[key(topic),parent]));

export function normalizeDirectionSelection(value) {
  const clean=String(value??"").trim();
  return canonicalNames.get(key(clean)) ?? topicParents.get(key(clean)) ?? clean;
}

export function officialDirectionOptions(current="") {
  const options=officialDirections.map(({code,name})=>[name,code+" "+name]);
  const selected=String(current??"").trim();
  if (selected && !options.some(([value])=>value===selected)) options.push([selected,"Тема каталога: "+selected]);
  return options;
}

export function matchesCatalogueDirection(preference,topic) {
  return key(preference)===key(topic) || key(topicParents.get(key(topic)))===key(preference);
}
