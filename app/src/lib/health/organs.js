// The parts of the hologram you can touch: which meshes of the anatomy model (public/health/body.glb, adapted from
// BodyParts3D by open-anatomy-3d, CC BY 4.0) belong to each, their colour, and which Salle muscles light each muscle.

export const ATTRIBUTION = 'Anatomie : BodyParts3D © DBCLS (CC BY 4.0), adaptée par open-anatomy-3d (CC BY 4.0).';

// anchor: the mesh the label points at (one lung, one kidney, the stomach), so labels don't all land on the midline
export const ORGANS = [
  { id: 'brain', name: 'Cerveau', color: '#b48cff', anchor: 'brain', meshes: ['brain', 'cerebellum', 'brainstem'] },
  { id: 'heart', name: 'Cœur', color: '#ff5c82', anchor: 'heart', meshes: ['heart', 'coronary_arteries', 'aorta', 'vena_cava_superior', 'vena_cava_inferior', 'pulmonary_vessels'] },
  { id: 'lungs', name: 'Poumons', color: '#5ad2ff', anchor: 'lung_r', meshes: ['lung_l', 'lung_r', 'bronchi', 'trachea'] },
  { id: 'digestion', name: 'Digestion', color: '#ffba5c', anchor: 'stomach', meshes: ['stomach', 'liver', 'gallbladder', 'pancreas', 'spleen', 'small_intestine', 'colon', 'esophagus'] },
  { id: 'kidneys', name: 'Reins', color: '#5cf0c8', anchor: 'kidney_r', meshes: ['kidney_l', 'kidney_r', 'ureter_l', 'ureter_r', 'bladder', 'adrenal_l', 'adrenal_r'] },
];

// mesh (without _l/_r) → the Salle muscles (core/gym.py MUSCLES) that make it glow
export const MUSCLE_MESHES = {
  chest_muscles: ['chest'],
  deltoid: ['front_delts', 'side_delts', 'rear_delts'],
  shoulder_muscles: ['side_delts', 'rear_delts'],
  rotator_cuff: ['rear_delts'],
  upper_arm_muscles: ['biceps', 'triceps'],
  forearm_muscles: ['forearms'],
  trapezius: ['traps', 'upper_back'],
  back_muscles: ['lats', 'upper_back', 'lower_back'],
  abdominal_muscles: ['abs', 'obliques'],
  gluteal: ['glutes', 'abductors'],
  iliopsoas: ['abs'],
  quadriceps: ['quads'],
  hamstrings: ['hamstrings'],
  adductors: ['adductors'],
  calf: ['calves'],
  shin_muscles: ['calves'],
  neck_muscles: ['neck', 'traps'],
};
export const MUSCLE_NAMES = {
  chest_muscles: 'Pectoraux', deltoid: 'Deltoïdes', shoulder_muscles: 'Épaules', rotator_cuff: 'Coiffe des rotateurs',
  upper_arm_muscles: 'Biceps et triceps', forearm_muscles: 'Avant-bras', trapezius: 'Trapèzes', back_muscles: 'Dos',
  abdominal_muscles: 'Abdos et obliques', gluteal: 'Fessiers', iliopsoas: 'Psoas', quadriceps: 'Quadriceps',
  hamstrings: 'Ischios', adductors: 'Adducteurs', calf: 'Mollets', shin_muscles: 'Tibias', neck_muscles: 'Cou',
};
export const BONES = ['skull', 'mandible', 'spine_cervical', 'spine_thoracic', 'spine_lumbar', 'ribs_l', 'ribs_r', 'sternum',
  'clavicle_l', 'clavicle_r', 'scapula_l', 'scapula_r', 'humerus_l', 'humerus_r', 'forearm_l', 'forearm_r', 'hand_l', 'hand_r',
  'pelvis', 'femur_l', 'femur_r', 'patella_l', 'patella_r', 'lower_leg_l', 'lower_leg_r', 'foot_l', 'foot_r'];

// weekly hard-set level (core/gym.py LEVELS: rien, léger, moyen, optimal, élevé) → glow colour
export const LEVEL_COLORS = ['#3d6f99', '#4fb3ff', '#5cf0c8', '#a6ff5c', '#ffb05c'];

export const muscleBase = (name) => name.replace(/_(l|r)$/, '');

// Looks of the hologram (Santé > the ⋯ of the hologram): colours of each kind of mesh, of the projector base and
// whether the scan band runs. `organ: null` keeps each organ's own colour.
export const LOOKS = {
  couleurs: { name: 'Blanc et couleurs', skin: '#eef4ff', bone: '#ffffff', muscle: '#c3cfdd', organ: null, accent: '#ffffff', glow: [1, 1, 1], scan: false },
  blanc: { name: 'Tout blanc', skin: '#f4f7ff', bone: '#ffffff', muscle: '#c9d3e0', organ: '#ffffff', accent: '#ffffff', glow: [1, 1, 1], scan: false },
  // same colours as 'couleurs', drawn as a cloud of glowing points that grows out of the spine
  points: { name: 'Nuage de points', skin: '#e8f0ff', bone: '#ffffff', muscle: '#b9c6d6', organ: null, accent: '#ffffff', glow: [1, 1, 1], scan: false, points: true, dots: 3.4 },
  // 'couleurs' and 'points' together: the glowing surfaces, softer, under a fine dust of points
  mixte: { name: 'Mixte', skin: '#e8f0ff', bone: '#ffffff', muscle: '#b9c6d6', organ: null, accent: '#ffffff', glow: [1, 1, 1], scan: false, points: true, surfaces: 0.55, dots: 2.2 },
  cyan: { name: 'Cyan', skin: '#4fc3ff', bone: '#cfe8ff', muscle: '#3fa9e0', organ: null, accent: '#5ad2ff', glow: [0.6, 0.85, 1], scan: true },
};
