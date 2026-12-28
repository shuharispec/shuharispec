// Isolated Mock Data for Issue #9 Prototype (/portfolio roadmap)
// Matches Slice A snapshot schema + Slice B CPM, Conflicts, and Prioritization contracts.
// Prototype-only: stripped in Development (replaced by CLI --mock / live snapshot payloads).

window.PORTFOLIO_MOCK_STATES = {
  filled: {
    capturedAt: "2026-12-28T20:00:00Z",
    hub: "shuharispec-hub",
    timelineStart: "2027-01-04",
    timelineEnd: "2027-02-26",
    criticalPathDurationDays: 39,
    objectives: [
      { id: "OBJ-1", title: "Launch ShuhariSpec Ecosystem", weight: 100, targetDate: "2027-02-20", color: "#38BDF8" },
      { id: "OBJ-2", title: "Developer Portal & Docs v1", weight: 65, targetDate: "2027-02-25", color: "#14B8A6" }
    ],
    satellites: {
      "brand-and-ops": {
        name: "Brand & Ops",
        status: "live",
        staleWarning: null,
        velocitySpPerWeek: 10
      },
      "content-studio": {
        name: "Content Studio",
        status: "live",
        staleWarning: null,
        velocitySpPerWeek: 13
      },
      "docs-portal": {
        name: "Docs Portal",
        status: "cached",
        staleWarning: "Satellite unreachable at 2026-12-28T20:00:00Z; using cached snapshot from 2026-12-24T18:15:00Z.",
        velocitySpPerWeek: 8
      }
    },
    conflicts: [
      {
        severity: "HIGH",
        userId: "wladimir-lotufo",
        overlapStart: "2027-01-11",
        overlapEnd: "2027-01-22",
        wipLimit: 2,
        activeCount: 2,
        criticalPathCount: 2,
        items: [
          { satellite: "brand-and-ops", id: 12, title: "Lock brand visual guidelines", isCriticalPath: true },
          { satellite: "content-studio", id: 15, title: "Launch ecosystem landing page", isCriticalPath: true }
        ]
      },
      {
        severity: "MEDIUM",
        userId: "ana-silva",
        overlapStart: "2027-01-25",
        overlapEnd: "2027-02-05",
        wipLimit: 2,
        activeCount: 3,
        criticalPathCount: 1,
        items: [
          { satellite: "content-studio", id: 18, title: "Interactive onboarding tour", isCriticalPath: false },
          { satellite: "docs-portal", id: 7, title: "API reference auto-gen", isCriticalPath: true },
          { satellite: "brand-and-ops", id: 19, title: "Social launch kit assets", isCriticalPath: false }
        ]
      }
    ],
    items: [
      {
        key: "brand-and-ops#12",
        satellite: "brand-and-ops",
        id: 12,
        title: "Lock brand visual guidelines",
        objectiveId: "OBJ-1",
        stage: "Development",
        priority: "prio:high",
        recommendedPriority: "prio:high",
        rankScore: 150,
        spBaseline: 5,
        spRevised: 8,
        startDate: "2027-01-04",
        endDate: "2027-01-15",
        dateSource: "dated",
        dueDate: "2027-01-15",
        driftDays: 3,
        es: 0, ef: 11, ls: 0, lf: 11, slack: 0,
        isCriticalPath: true,
        canonicalAssignees: ["wladimir-lotufo"]
      },
      {
        key: "brand-and-ops#19",
        satellite: "brand-and-ops",
        id: 19,
        title: "Social launch kit assets",
        objectiveId: "OBJ-1",
        stage: "DevBacklog",
        priority: "prio:low",
        recommendedPriority: "prio:medium",
        rankScore: 85,
        spBaseline: 5,
        spRevised: null,
        startDate: "2027-01-22",
        endDate: "2027-02-02",
        dateSource: "projected",
        dueDate: null,
        driftDays: 0,
        es: 18, ef: 29, ls: 26, lf: 37, slack: 8,
        isCriticalPath: false,
        canonicalAssignees: ["ana-silva"]
      },
      {
        key: "content-studio#15",
        satellite: "content-studio",
        id: 15,
        title: "Launch ecosystem landing page",
        objectiveId: "OBJ-1",
        stage: "DevBacklog",
        priority: "prio:medium",
        recommendedPriority: "prio:high",
        rankScore: 145,
        spBaseline: 8,
        spRevised: null,
        startDate: "2027-01-16",
        endDate: "2027-01-29",
        dateSource: "dated",
        dueDate: "2027-01-29",
        driftDays: 5,
        es: 12, ef: 25, ls: 12, lf: 25, slack: 0,
        isCriticalPath: true,
        canonicalAssignees: ["wladimir-lotufo"]
      },
      {
        key: "content-studio#18",
        satellite: "content-studio",
        id: 18,
        title: "Interactive onboarding tour",
        objectiveId: "OBJ-2",
        stage: "Refin",
        priority: "prio:medium",
        recommendedPriority: "prio:medium",
        rankScore: 72,
        spBaseline: 13,
        spRevised: null,
        startDate: "2027-01-25",
        endDate: "2027-02-01",
        dateSource: "projected",
        dueDate: null,
        driftDays: 0,
        es: 21, ef: 28, ls: 29, lf: 36, slack: 8,
        isCriticalPath: false,
        canonicalAssignees: ["ana-silva"]
      },
      {
        key: "content-studio#21",
        satellite: "content-studio",
        id: 21,
        title: "Telemetry consent banner",
        objectiveId: "OBJ-2",
        stage: "Open",
        priority: "prio:low",
        recommendedPriority: "prio:low",
        rankScore: 30,
        spBaseline: null,
        spRevised: null,
        startDate: null,
        endDate: null,
        dateSource: "unscheduled",
        dueDate: null,
        driftDays: 0,
        es: null, ef: null, ls: null, lf: null, slack: null,
        isCriticalPath: false,
        canonicalAssignees: []
      },
      {
        key: "docs-portal#7",
        satellite: "docs-portal",
        id: 7,
        title: "API reference auto-gen",
        objectiveId: "OBJ-1",
        stage: "QA",
        priority: "prio:high",
        recommendedPriority: "prio:high",
        rankScore: 140,
        spBaseline: 8,
        spRevised: null,
        startDate: "2027-01-30",
        endDate: "2027-02-12",
        dateSource: "projected",
        dueDate: null,
        driftDays: -2,
        es: 26, ef: 39, ls: 26, lf: 39, slack: 0,
        isCriticalPath: true,
        canonicalAssignees: ["ana-silva"]
      },
      {
        key: "docs-portal#11",
        satellite: "docs-portal",
        id: 11,
        title: "Plugin migration guide",
        objectiveId: "OBJ-2",
        stage: "Development",
        priority: "prio:medium",
        recommendedPriority: "prio:low",
        rankScore: 55,
        spBaseline: 5,
        spRevised: 5,
        startDate: "2027-02-02",
        endDate: "2027-02-10",
        dateSource: "dated",
        dueDate: "2027-02-10",
        driftDays: 0,
        es: 29, ef: 37, ls: 31, lf: 39, slack: 2,
        isCriticalPath: false,
        canonicalAssignees: ["marcos-dev"]
      },
      {
        key: "docs-portal#14",
        satellite: "docs-portal",
        id: 14,
        title: "Glossary cross-linking",
        objectiveId: "OBJ-2",
        stage: "RefinBacklog",
        priority: "prio:low",
        recommendedPriority: "prio:low",
        rankScore: 25,
        spBaseline: null,
        spRevised: null,
        startDate: null,
        endDate: null,
        dateSource: "unscheduled",
        dueDate: null,
        driftDays: 0,
        es: null, ef: null, ls: null, lf: null, slack: null,
        isCriticalPath: false,
        canonicalAssignees: []
      }
    ],
    dependencies: [
      { from: "brand-and-ops#12", to: "content-studio#15", type: "blocks", note: "Brand guide must be locked before landing page" },
      { from: "content-studio#15", to: "docs-portal#7", type: "blocks", note: "Landing page URLs referenced in API docs" },
      { from: "brand-and-ops#12", to: "brand-and-ops#19", type: "blocks", note: "Visual tokens required for social kit" },
      { from: "content-studio#18", to: "docs-portal#11", type: "blocks", note: "Onboarding flow screenshots" }
    ]
  },

  empty: {
    capturedAt: "2026-12-28T20:00:00Z",
    hub: "shuharispec-hub",
    objectives: [],
    satellites: {},
    conflicts: [],
    items: [],
    dependencies: []
  },

  loading: {
    capturedAt: "2026-12-28T20:00:00Z",
    hub: "shuharispec-hub"
  },

  error: {
    capturedAt: "2026-12-28T20:00:00Z",
    hub: "shuharispec-hub",
    errorCode: "DEPENDENCY_CYCLE",
    cyclePath: ["brand-and-ops#12", "content-studio#15", "docs-portal#7", "brand-and-ops#12"],
    message: "Cycle detected in docs/portfolio/objectives.json dependencies. Resolve the cycle before running /portfolio roadmap or /portfolio prioritize."
  }
};
