// Registry shared by the frontend tests, shaped like GET /registry:
//   L01: ST01 > R10, ST02 > R20      L02: ST01 > R10      L03 (inactive)
//   Motore 4500: M-4500 (L01), M-4501 (L01, L02)      Albero A20: A20-01 (L02)

export const REGISTRY = {
  plant: { code: "STAB1", name: "Stabilimento di prova" },
  lines: [
    { id: 1, code: "L01", name: "Assemblaggio", is_active: true },
    { id: 2, code: "L02", name: "Lavorazioni", is_active: true },
    { id: 3, code: "L03", name: "Dismessa", is_active: false },
  ],
  stations: [
    { id: 11, line_id: 1, code: "ST01", name: "Carico", position: 10, is_active: true },
    { id: 12, line_id: 1, code: "ST02", name: "Avvitatura", position: 20, is_active: true },
    { id: 21, line_id: 2, code: "ST01", name: "Carico grezzi", position: 10, is_active: true },
  ],
  components: [
    { id: 111, line_id: 1, station_id: 11, code: "R10", name: "Robot di carico", component_type: "robot", manufacturer_model: null, is_active: true },
    { id: 121, line_id: 1, station_id: 12, code: "R20", name: "Robot avvitatore", component_type: "robot", manufacturer_model: null, is_active: true },
    { id: 211, line_id: 2, station_id: 21, code: "R10", name: "Robot di carico", component_type: "robot", manufacturer_model: null, is_active: true },
  ],
  models: [
    { id: 100, name: "Motore 4500", is_active: true },
    { id: 200, name: "Albero A20", is_active: true },
  ],
  variants: [
    { id: 101, model_id: 100, code: "M-4500", line_ids: [1], is_active: true },
    { id: 102, model_id: 100, code: "M-4501", line_ids: [1, 2], is_active: true },
    { id: 201, model_id: 200, code: "A20-01", line_ids: [2], is_active: true },
  ],
};
