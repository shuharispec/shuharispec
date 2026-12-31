// Isolated mock dataset for Issue #14 UI Prototype (Executive Summary, Calendar Zoom, Milestones, Team-Map Critical Chain)
window.PORTFOLIO_ISSUE14_MOCK = {
  capturedAt: "2026-12-29T16:15:00Z",
  referenceDate: "2026-12-29",
  hub: "shuharispec-ecosystem",
  scheduling: {
    mode: "per-assignee",
    workdaysOnly: true,
    defaultDays: 3,
    bugSlotDays: 1,
    atRiskSlackDays: 2
  },
  objectives: [
    {
      id: "OBJ-1",
      title: "Q1 Ecosystem Core & Billing",
      weight: 100,
      status: "active",
      milestones: [
        {
          id: "M1",
          title: "Scheduler MVP",
          targetDate: "2027-01-08",
          items: [
            { satellite: "shuharispec", issueId: 11 },
            { satellite: "shuharispec", issueId: 14 }
          ]
        },
        {
          id: "M2",
          title: "Billing Beta",
          targetDate: "2027-01-19"
        }
      ],
      items: [
        { satellite: "shuharispec", issueId: 11 },
        { satellite: "shuharispec", issueId: 14 },
        { satellite: "my-app", issueId: 42 }
      ]
    },
    {
      id: "OBJ-2",
      title: "Brand & Content Launch",
      weight: 60,
      status: "active",
      milestones: [
        {
          id: "M3",
          title: "Content Live",
          targetDate: "2027-01-22"
        }
      ],
      items: [
        { satellite: "content-studio", issueId: 7 },
        { satellite: "my-app", issueId: 45 }
      ]
    }
  ],
  dependencies: [
    {
      from: { satellite: "shuharispec", issueId: 11 },
      to: { satellite: "shuharispec", issueId: 14 },
      type: "blocks",
      note: "Scheduler base required for v2"
    },
    {
      from: { satellite: "shuharispec", issueId: 14 },
      to: { satellite: "my-app", issueId: 42 },
      type: "blocks",
      note: "Billing rollout depends on roadmap v2"
    }
  ],
  satellites: {
    "shuharispec": { name: "ShuhariSpec Toolkit", status: "live", velocitySpPerWeek: 13 },
    "my-app": { name: "My App (SaaS)", status: "live", velocitySpPerWeek: 10 },
    "content-studio": { name: "Content Studio", status: "cached", staleWarning: "Offline cached snapshot", velocitySpPerWeek: 8 }
  },
  issues: [
    {
      id: 11, satellite: "shuharispec", title: "Queue-based capacity scheduler",
      stage: "QA", priority: "prio:high", spEffective: 13, spSource: "baseline", durationDays: 0,
      startDate: "2026-12-29", endDate: "2026-12-29", objectiveId: "OBJ-1", objectiveWeight: 100,
      canonicalAssignees: ["wladimir-lotufo"], resourceSource: "assignee", isCriticalPath: false
    },
    {
      id: 14, satellite: "shuharispec", title: "Portfolio Roadmap v2 (Executive & Zoom)",
      stage: "Development", priority: "prio:high", spEffective: 13, spSource: "baseline", durationDays: 5,
      startDate: "2026-12-29", endDate: "2027-01-04", objectiveId: "OBJ-1", objectiveWeight: 100,
      canonicalAssignees: ["wladimir-lotufo"], resourceSource: "team-map", isCriticalPath: true
    },
    {
      id: 42, satellite: "my-app", title: "Multi-tenant billing checkout flow",
      stage: "DevBacklog", priority: "prio:high", spEffective: 8, spSource: "draft", durationDays: 4,
      startDate: "2027-01-05", endDate: "2027-01-08", objectiveId: "OBJ-1", objectiveWeight: 100,
      canonicalAssignees: ["wladimir-lotufo"], resourceSource: "team-map", isCriticalPath: true
    },
    {
      id: 45, satellite: "my-app", title: "Fix webhook retry backoff header",
      stage: "DevBacklog", priority: "prio:medium", spEffective: 0, spSource: "bug", durationDays: 1,
      startDate: "2027-01-11", endDate: "2027-01-11", objectiveId: "OBJ-2", objectiveWeight: 60,
      canonicalAssignees: ["wladimir-lotufo"], resourceSource: "team-map", isCriticalPath: true
    },
    {
      id: 7, satellite: "content-studio", title: "Draft ecosystem onboarding guide",
      stage: "RefinBacklog", priority: "prio:low", spEffective: null, spSource: "default_est", durationDays: 3,
      startDate: "2027-01-12", endDate: "2027-01-14", objectiveId: "OBJ-2", objectiveWeight: 60,
      canonicalAssignees: ["ana-silva"], resourceSource: "team-map", isCriticalPath: false
    }
  ]
};
