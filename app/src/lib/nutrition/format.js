// Small helpers of the Nutrition page.
export const SLOT_ICON = { breakfast: '☕', lunch: '🍽', snack: '🥜', home_snack: '🥛', dinner: '🌙', extra: '+' };

export const r0 = (n) => Math.round(n ?? 0);
export const nf = (n) => Math.round(n ?? 0).toLocaleString('fr-FR');
export const g1 = (n) => String(Math.round((n ?? 0) * 10) / 10).replace('.', ',');

export function per100Line(f) {
  const p = f.per100 || {};
  const bits = [];
  if (p.protein != null) bits.push(`P ${g1(p.protein)}`);
  if (p.carbs != null) bits.push(`G ${g1(p.carbs)}`);
  if (p.fat != null) bits.push(`L ${g1(p.fat)}`);
  return `${bits.join(' · ')} /100 ${f.unit === 'ml' ? 'ml' : 'g'}`;
}

// A line of a meal from a food and a weight (same rounding as the server).
export function line(food, grams) {
  const p = food.per100;
  const v = (n) => Math.round(((p[n] ?? 0) * grams) / 10) / 10;
  return { food_key: food.key ?? null, name: food.brand ? `${food.name} · ${food.brand}` : food.name, grams,
    per100: { kcal: p.kcal ?? 0, protein: p.protein ?? 0, carbs: p.carbs ?? 0, fat: p.fat ?? 0 },
    kcal: v('kcal'), protein: v('protein'), carbs: v('carbs'), fat: v('fat'), image: food.image ?? null };
}

export function regrams(item, grams) {
  const p = item.per100;
  const v = (n) => Math.round(((p[n] ?? 0) * grams) / 10) / 10;
  return { ...item, grams, kcal: v('kcal'), protein: v('protein'), carbs: v('carbs'), fat: v('fat') };
}

export function totals(items) {
  const t = { kcal: 0, protein: 0, carbs: 0, fat: 0 };
  for (const i of items) for (const k in t) t[k] += i[k] ?? 0;
  return t;
}

// Default meal for a clock time (the server knows the real plan; this is only the first guess).
export function slotNow() {
  const h = new Date().getHours();
  return h < 10 ? 'breakfast' : h < 15 ? 'lunch' : h < 18 ? 'home_snack' : 'dinner';
}

export const TIPS = [
  ['Vue du dessus', 'Tiens le téléphone au-dessus de l’assiette, tout le plat dans le cadre.'],
  ['Une échelle', 'Laisse une fourchette ou ta main à côté : Milon s’en sert pour mesurer.'],
  ['Bonne lumière', 'Évite le contre-jour et le flash, la lumière du jour suffit.'],
  ['Ce qui ne se voit pas', 'Écris l’huile, le beurre, la sauce ou le sucre ajoutés.'],
  ['Les quantités', 'Si tu as pesé ou compté (2 œufs, 200 g de riz), écris-le : c’est prioritaire.'],
];
