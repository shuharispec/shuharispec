// Isolated mock dataset for Issue #11 UI Prototype (Queue-Based Capacity Scheduler, Guardrails & What-If)
window.PORTFOLIO_ISSUE11_MOCK = {
  capturedAt: "2026-12-28T20:30:00Z",
  hub: "shuharispec-ecosystem",
  scheduling: {
    mode: "serial",
    workdaysOnly: true,
    defaultDays: 3,
    bugSlotDays: 1,
    startDate: "2026-12-29"
  },
  objectives: [
    {
      id: "OBJ-1",
      title: "Q1 Ecosystem Core & Billing",
      weight: 100,
      targetDate: "2027-01-12",
      items: [
        { satellite: "shuharispec", issueId: 10 },
        { satellite: "shuharispec", issueId: 11 },
        { satellite: "my-app", issueId: 42 }
      ]
    },
    {
      id: "OBJ-2",
      title: "Brand & Content Launch",
      weight: 60,
      targetDate: "2027-01-20",
      items: [
        { satellite: "content-studio", issueId: 7 },
        { satellite: "my-app", issueId: 45 }
      ]
    }
  ],
  dependencies: [
    {
      from: { satellite: "shuharispec", issueId: 10 },
      to: { satellite: "shuharispec", issueId: 11 },
      type: "blocks",
      note: "Draft/Adapter SP fields required by scheduler"
    },
    {
      from: { satellite: "shuharispec", issueId: 11 },
      to: { satellite: "my-app", issueId: 42 },
      type: "blocks",
      note: "Portfolio roadmap rolls out to app hub"
    }
  ],
  schedulingOrder: [],
  satellites: {
    "shuharispec": { name: "ShuhariSpec Toolkit", status: "live", velocitySpPerWeek: 13 },
    "my-app": { name: "My App (SaaS)", status: "live", velocitySpPerWeek: 10 },
    "content-studio": { name: "Content Studio", status: "cached", staleWarning: "Offline fallback snapshot from 2026-12-27", velocitySpPerWeek: 8 },
    "legacy-archive": { name: "Legacy Archive", status: "live", velocitySpPerWeek: 5 }
  },
  issues: [
    {
      id: 10,
      satellite: "shuharispec",
      title: "Progressive draft-to-baseline SP & adapter sync",
      issueType: "feature",
      stage: "QA",
      priority: "prio:high",
      spEffective: 8,
      spSource: "baseline",
      dueDate: "2027-01-01",
      milestone: { title: "v1.2.0", dueDate: "2027-01-06" },
      canonicalAssignees: ["wladimir-lotufo"]
    },
    {
      id: 11,
      satellite: "shuharispec",
      title: "Queue-based capacity scheduler & What-If simulator",
      issueType: "feature",
      stage: "Development",
      priority: "prio:high",
      spEffective: 13,
      spSource: "baseline",
      dueDate: null,
      milestone: { title: "v1.2.0", dueDate: "2027-01-06" },
      canonicalAssignees: ["wladimir-lotufo"]
    },
    {
      id: 42,
      satellite: "my-app",
      title: "Multi-tenant billing checkout flow",
      issueType: "feature",
      stage: "DevBacklog",
      priority: "prio:high",
      spEffective: 8,
      spSource: "draft",
      dueDate: null,
      milestone: { title: "Beta Release", dueDate: "2027-01-11" },
      canonicalAssignees: ["wladimir-lotufo"]
    },
    {
      id: 45,
      satellite: "my-app",
      title: "Fix webhook retry backoff header",
      issueType: "bug",
      stage: "DevBacklog",
      priority: "prio:medium",
      spEffective: 0,
      spSource: "bug",
      dueDate: "2027-01-15",
      milestone: null,
      canonicalAssignees: ["wladimir-lotufo"]
    },
    {
      id: 7,
      satellite: "content-studio",
      title: "Draft ecosystem onboarding guide",
      issueType: "feature",
      stage: "RefinBacklog",
      priority: "prio:low",
      spEffective: null,
      spSource: "none",
      dueDate: null,
      milestone: { title: "Docs M1", dueDate: "2027-01-22" },
      canonicalAssignees: ["ana-silva"]
    }
  ]
};
