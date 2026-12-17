// La carte du QG : où sont les îles, et ce qu'il y a dessus.
// Chaque île = une base PixelLab (île vide) + des objets posés dessus (bâtiments, bureaux, arbres, décors).
// Positions des objets en coordonnées du plateau : u vers le bas-droite, v vers le bas-gauche, de -1 à 1
// (u = v = -1 : coin du fond ; u = v = 1 : coin de devant). Le point donné est le pied de l'objet.
// Images : /qg/v3 (générées avec PixelLab pour Eterland). Tailles : sizes.json.

export const BASES = {
  // c = centre du plateau dans l'image, hw/hh = demi-largeur/demi-hauteur du losange du plateau
  olympe: { src: 'v3/base_olympe.png', w: 576, h: 560, c: [288, 145], hw: 250, hh: 131 },
  std: { src: 'v3/base_std.png', w: 400, h: 400, c: [200, 125], hw: 200, hh: 100 },
};

// Les six places autour d'Olympe : ses quatre faces (ponts face à face) et ses deux pointes est et ouest.
const G = 160; // écart entre les plateaux
const face = (sx, sy) => [sx * (225 + G * 0.886), sy * (115.5 + G * 0.464)];
export const PLACES = { nw: face(-1, -1), ne: face(1, -1), e: [425 + 1.77 * G, 0], se: face(1, 1), sw: face(-1, 1), w: [-(425 + 1.77 * G), 0] };

// o: [image, u, v, options] ; options : r = rayon de la zone où l'on ne marche pas (0 = on passe à travers),
// mirror (île) = base retournée pour varier ; desk = bureau de cet agent (il s'y tient quand il travaille), flip = image retournée, anim = eau | lave
export const ISLANDS = [
  { id: 'olympe', base: 'olympe', at: [0, 0], o: [
    ['bat_olympe', -0.5, -0.5, { r: 96 }],
    ['chouette', 0.42, -0.72, { r: 40 }],
    ['banniere', -0.92, -0.42, { r: 6 }], ['banniere', -0.42, -0.92, { r: 6 }],
    ['brasero', -0.12, -0.32, { r: 10 }], ['brasero', -0.32, -0.12, { r: 10 }],
    ['olive', 0.05, -0.86, { r: 9 }], ['cerisier', -0.86, 0.06, { r: 9 }], ['cerisier', 0.82, -0.3, { r: 9 }],
    ['cypres', -0.9, 0.42, { r: 5 }], ['cypres', 0.6, -0.92, { r: 5 }],
    ['fontaine', 0.42, 0.5, { r: 52, anim: 'eau' }],
    ['bureau_1', 0.02, 0.18, { r: 26, desk: 'athena' }],
    ['banc_marbre', 0.82, 0.25, { r: 18 }], ['banc_marbre', 0.22, 0.86, { r: 18, flip: true }],
    ['tulipes', -0.55, 0.62, { r: 0 }], ['lavande', 0.66, -0.05, { r: 0 }],
    ['jardiniere', -0.62, 0.3, { r: 10 }], ['statue', 0.9, 0.62, { r: 10 }],
  ] },
  { id: 'vigie', base: 'std', mirror: true, place: 'nw', o: [
    ['bat_vigie', -0.45, -0.25, { r: 52 }],
    ['pin', 0.3, -0.85, { r: 6 }], ['pin', 0.6, -0.7, { r: 6 }], ['pin', -0.85, 0.3, { r: 6 }], ['pin', -0.65, 0.65, { r: 6 }],
    ['bureau_4', 0.35, 0.05, { r: 24, desk: 'argos' }],
    ['lanterne', 0.75, 0.35, { r: 6 }], ['cristal', -0.2, 0.7, { r: 12 }], ['fougere', 0.75, -0.35, { r: 0 }],
    ['banc', -0.1, 0.35, { r: 14 }],
  ] },
  { id: 'gymnase', base: 'std', place: 'ne', o: [
    ['bat_gymnase', -0.45, -0.4, { r: 78 }],
    ['halteres', 0.45, -0.55, { r: 16 }], ['mannequin', 0.68, -0.2, { r: 8 }],
    ['bureau_7', 0.25, 0.25, { r: 24, desk: 'coach' }],
    ['olive', -0.85, 0.35, { r: 8 }], ['olive', 0.9, 0.3, { r: 8 }], ['cypres', -0.55, 0.75, { r: 5 }],
    ['puits', -0.25, 0.62, { r: 14 }], ['banc', 0.68, 0.72, { r: 14 }],
  ] },
  { id: 'archives', base: 'std', mirror: true, place: 'e', o: [
    ['bat_archives', 0.15, -0.55, { r: 70 }],
    ['fontaine_arcenciel', 0.85, 0.05, { r: 34, anim: 'eau' }],
    ['bureau_5', 0.15, 0.4, { r: 24, desk: 'mnemosyne' }], ['bureau_9', 0.65, 0.6, { r: 24, desk: 'iris' }],
    ['champignons', -0.6, -0.55, { r: 0 }], ['bouleau', 0.2, 0.9, { r: 6 }], ['glycine', 0.85, -0.6, { r: 8 }],
    ['fougere', -0.3, 0.75, { r: 0 }], ['lanterne', -0.55, 0.35, { r: 6 }],
  ] },
  { id: 'tresor', base: 'std', place: 'se', o: [
    ['bat_tresor', 0.3, -0.5, { r: 66 }],
    ['coffre', 0.8, -0.05, { r: 14 }], ['pieces', 0.8, 0.3, { r: 0 }],
    ['bureau_2', 0.25, 0.35, { r: 24, desk: 'joseph' }],
    ['palmier', -0.75, -0.75, { r: 6 }], ['palmier', -0.2, 0.85, { r: 6 }], ['tonneaux', -0.6, 0.55, { r: 18 }],
    ['bureau_15', 0.75, 0.7, { r: 24 }], ['reverbere', -0.55, -0.05, { r: 5 }],
  ] },
  { id: 'muses', base: 'std', mirror: true, place: 'sw', o: [
    ['bat_muses', -0.6, 0.05, { r: 64 }],
    ['bureau_13', 0.35, -0.2, { r: 22, desk: 'sheherazade' }], ['bureau_6', 0.75, 0.15, { r: 22, desk: 'dedale' }],
    ['bureau_8', 0.1, 0.5, { r: 22, desk: 'hephaistos' }], ['bureau_0', 0.6, 0.65, { r: 22, desk: 'pheme' }],
    ['cerisier', -0.85, -0.6, { r: 8 }], ['erable', -0.3, 0.85, { r: 8 }], ['tulipes', -0.25, -0.5, { r: 0 }], ['lanterne', 0.2, 0.1, { r: 6 }],
  ] },
  { id: 'forge', base: 'std', place: 'w', o: [
    ['bat_forge', -0.45, -0.4, { r: 60 }],
    ['lave', -0.15, 0.55, { r: 42, anim: 'lave' }],
    ['bureau_14', 0.35, 0.05, { r: 24, desk: 'reglages' }], ['bureau_11', 0.65, 0.6, { r: 24, desk: 'heimdall' }],
    ['bureau_3', 0.25, -0.6, { r: 24 }], ['brasero', -0.1, -0.05, { r: 10 }],
    ['rocher', -0.85, 0.8, { r: 14 }], ['tonneaux', -0.8, -0.2, { r: 16 }], ['cristal', 0.3, 0.9, { r: 10 }],
  ] },
];

// Ponts : vers Olympe (grands, en pierre et bois, lanternes et bannières), puis entre voisins (cordes).
export const BRIDGES = [
  ...['vigie', 'gymnase', 'archives', 'tresor', 'muses', 'forge'].map((id) => ({ a: 'olympe', b: id, main: true })),
  { a: 'vigie', b: 'gymnase' }, { a: 'gymnase', b: 'archives' }, { a: 'archives', b: 'tresor' },
  { a: 'muses', b: 'forge' }, { a: 'forge', b: 'vigie' },
];

// Places libres (« + Nouveau pôle ») et îlots lointains du décor
export const GHOSTS = [{ id: 'ghost0', at: [0, -430], img: 'chantier_0', from: 'olympe' }, { id: 'ghost1', at: [0, 520], img: 'chantier_2', from: 'olympe' }];
