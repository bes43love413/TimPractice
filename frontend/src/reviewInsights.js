import {numberRu} from './reviewFields.js';

export const ratingScale = [5, 4, 3, 2, 1];

// The public endpoint intentionally omits the author, application and pay.
export function publicRows(rows) {
  return rows.filter(row => Number.isInteger(row?.rating) && row.rating >= 1 && row.rating <= 5 && typeof row.tasks === 'string')
    .map(({rating, tasks}) => ({rating, tasks}));
}

export function ratingDistribution(rows) {
  const counts = Array(6).fill(0);
  rows.forEach(({rating}) => { if (Number.isInteger(rating) && rating >= 1 && rating <= 5) counts[rating]++; });
  const total = counts.reduce((a, b) => a + b, 0);
  return ratingScale.map(rating => ({
    rating, count: counts[rating], share: total ? counts[rating] * 100 / total : 0,
  }));
}

export const rowsWithRating = (rows, rating) => rating === '' ? rows : rows.filter(row => row.rating === Number(rating));

export function paymentInsight(amount, answered) {
  if (!Number.isInteger(answered) || answered < 1 || amount == null || !Number.isFinite(amount) || amount < 0) {
    return {value: 'Нет данных', note: 'Сумму никто не указал.'};
  }
  return {
    value: numberRu(amount) + ' ₽',
    note: (amount === 0 ? 'Указана нулевая оплата. ' : '') + 'Ответов об оплате: ' + numberRu(answered) + '.',
  };
}

export function questionInsight(metric) {
  const {yes, answered, percent} = metric || {};
  if (!Number.isInteger(answered) || answered <= 0 || !Number.isInteger(yes) || yes < 0 || yes > answered ||
      !Number.isFinite(percent) || percent < 0 || percent > 100) {
    return {value: 'Нет данных', note: 'Пока нет ответов', percent: null};
  }
  return {value: numberRu(percent) + ' %', note: 'Ответили «да»: ' + numberRu(yes) + ' из ' + numberRu(answered), percent};
}
