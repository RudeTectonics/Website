# Models

Architect-supplied buildings as glTF binary: `<project-id>.glb` (metres, +Y up, front facing the route).
Set `model: '<project-id>.glb'` on the project in `app/src/content/projects.ts`; the city swaps the
placeholder study for the model when the visitor comes within 650 m. See ASSET_REGISTER.md §6.
