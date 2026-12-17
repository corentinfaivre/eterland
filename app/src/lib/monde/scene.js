// La carte du QG : où sont les îles, et ce qu'il y a dessus.
// Chaque île a sa propre base PixelLab (thème du pôle, taille propre) ; on pose ensuite dessus bâtiments, bureaux,
// arbres et décors. Positions des objets en coordonnées du plateau : u vers le bas-droite, v vers le bas-gauche,
// de -1 à 1 (u = v = -1 : coin du fond ; u = v = 1 : coin de devant). Le point donné est le pied de l'objet.
// Le moteur vérifie que chaque objet tient entièrement sur son île (rien ne dépasse dans le vide).
// Images : /qg/v4 (générées avec PixelLab pour Eterland). Tailles des objets : sizes.json.

// c = centre du plateau dans l'image, hw/hh = demi-largeur/demi-hauteur du losange du plateau.
// anim = eau ou lave de la base qui ondule.
export const BASES = {
  olympe: { src: 'v4/iles/olympe.png', w: 624, h: 512, c: [312, 203], hw: 228, hh: 118 },
  forge: { src: 'v4/iles/forge.png', w: 397, h: 397, c: [198, 146], hw: 179, hh: 90, anim: 'lave' },
  gymnase: { src: 'v4/iles/gymnase.png', w: 387, h: 387, c: [193, 145], hw: 175, hh: 90 },
  vigie: { src: 'v4/iles/vigie.png', w: 370, h: 302, c: [185, 123], hw: 164, hh: 82 },
  archives: { src: 'v4/iles/archives.png', w: 371, h: 371, c: [186, 136], hw: 166, hh: 83, anim: 'eau' },
  tresor: { src: 'v4/iles/tresor.png', w: 358, h: 358, c: [179, 106], hw: 160, hh: 80, anim: 'eau' },
  muses: { src: 'v4/iles/muses.png', w: 380, h: 311, c: [189, 130], hw: 168, hh: 84, anim: 'eau' },
};

// Les six îles en anneau autour d'Olympe, comme sur une horloge vue en perspective :
// angle en degrés (0 = à droite, -90 = au fond), rayon en pixels du monde, dy = l'île flotte plus haut ou plus bas.
const RX = 610, RY = 410;
function place(deg, k = 1, dy = 0) {
  const a = (deg * Math.PI) / 180;
  return [Math.round(Math.cos(a) * RX * k), Math.round(Math.sin(a) * RY * k + dy)];
}

// o: [image, u, v, options] ; options : r = rayon de la zone où l'on ne marche pas (0 = on passe à travers),
// desk = bureau de cet agent (il s'y tient quand il travaille), flip = image retournée, anim = eau | lave.
// no = zones de la base où l'on ne marche pas (eau, lave, volcan) : [u, v, rayon] en unités du plateau.
export const ISLANDS = [
  { id: 'olympe', at: [0, 0], o: [
    ['bat_olympe', -0.46, -0.46, { r: 90 }],
    ['chouette', 0.55, -0.42, { r: 34 }],
    ['brasero', 0.1, -0.62, { r: 9 }], ['brasero', -0.62, 0.1, { r: 9 }],
    ['colonne', 0.74, -0.74, { r: 8 }], ['colonne', -0.74, 0.74, { r: 8 }],
    ['fontaine', -0.5, 0.48, { r: 46, anim: 'eau' }],
    ['banc_marbre', 0.66, 0.08, { r: 16, flip: true }],
    ['bureau_1', 0.28, 0.3, { r: 24, desk: 'athena' }],
  ] },
  { id: 'vigie', place: [-60, 1, -10], o: [
    ['bat_vigie', -0.42, -0.42, { r: 44 }],
    ['panneau', 0.14, -0.62, { r: 6 }], ['lanterne', 0.6, -0.3, { r: 6 }], ['lanterne', -0.62, 0.3, { r: 6 }],
    ['bureau_4', 0.3, 0.28, { r: 22, desk: 'argos' }],
  ] },
  { id: 'gymnase', place: [-120, 1, 0], o: [
    ['bat_gymnase', -0.43, -0.43, { r: 70 }],
    ['halteres', 0.5, -0.5, { r: 14 }], ['mannequin', 0.66, 0.02, { r: 7 }],
    ['olive', -0.62, 0.12, { r: 7 }], ['banc', -0.42, 0.56, { r: 14 }],
    ['bureau_7', 0.3, 0.3, { r: 22, desk: 'coach' }],
  ] },
  { id: 'archives', place: [0, 1.02, 6], o: [
    ['bat_archives', -0.42, -0.42, { r: 64 }],
    ['fontaine_arcenciel', 0.55, -0.45, { r: 30, anim: 'eau' }],
    ['champignons', -0.64, 0.24, { r: 0 }], ['lanterne', 0.7, 0.06, { r: 6 }],
    ['bureau_5', 0.32, 0.16, { r: 22, desk: 'mnemosyne' }], ['bureau_9', -0.16, 0.56, { r: 22, desk: 'iris' }],
  ], no: [[0.9, 0.35, 0.3]] },
  { id: 'tresor', place: [60, 1, 0], o: [
    ['bat_tresor', 0.4, -0.44, { r: 60 }],
    ['coffre', -0.36, 0.12, { r: 13 }], ['pieces', 0.66, 0.24, { r: 0 }], ['palmier', -0.66, 0.5, { r: 6 }],
    ['bureau_15', -0.08, 0.62, { r: 22 }], ['bureau_2', 0.42, 0.52, { r: 22, desk: 'joseph' }],
  ], no: [[-0.85, -0.3, 0.3]] },
  { id: 'muses', place: [120, 1, 10], o: [
    ['bat_muses', -0.45, -0.45, { r: 58 }],
    ['lavande', 0.24, -0.62, { r: 0 }], ['cerisier', -0.66, 0.08, { r: 7 }],
    ['bureau_13', 0.2, -0.06, { r: 20, desk: 'sheherazade' }], ['bureau_6', -0.3, 0.44, { r: 20, desk: 'dedale' }],
    ['bureau_8', 0.2, 0.44, { r: 20, desk: 'hephaistos' }], ['bureau_0', 0.64, 0.5, { r: 20, desk: 'pheme' }],
  ], no: [[0.85, -0.1, 0.35]] },
  { id: 'forge', place: [180, 1.02, -6], o: [
    ['bat_forge', -0.5, 0.34, { r: 54 }],
    ['lave', 0.44, -0.36, { r: 40, anim: 'lave' }],
    ['tonneaux', -0.5, -0.32, { r: 14 }], ['brasero', -0.14, -0.36, { r: 9 }],
    ['bureau_14', 0.46, 0.16, { r: 22, desk: 'reglages' }], ['bureau_11', 0.1, 0.62, { r: 22, desk: 'heimdall' }],
  ], no: [[-0.85, -0.85, 0.45], [0.9, 0.3, 0.3]] },
];
for (const isl of ISLANDS) if (isl.place) isl.at = place(...isl.place);

// Ponts. Vers Olympe : grands ponts solides en pierre, moitié dans la matière de l'île, moitié en marbre
// d'Olympe. Entre voisines : petits ponts, chacun différent.
export const BRIDGES = [
  ...['vigie', 'gymnase', 'archives', 'tresor', 'muses', 'forge'].map((id) => ({ a: id, b: 'olympe', main: true })),
  { a: 'gymnase', b: 'vigie', style: 'bois' }, { a: 'vigie', b: 'archives', style: 'corde' },
  { a: 'archives', b: 'tresor', style: 'racines' }, { a: 'tresor', b: 'muses', style: 'pierre' },
  { a: 'muses', b: 'forge', style: 'cristal' }, { a: 'forge', b: 'gymnase', style: 'chaine' },
];

// Places libres (« + Nouveau pôle »)
export const GHOSTS = [{ id: 'ghost0', at: [0, -560], img: 'chantier_0', from: 'olympe' }, { id: 'ghost1', at: [0, 590], img: 'chantier_2', from: 'olympe' }];
