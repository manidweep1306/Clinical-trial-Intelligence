import {
  Brain,
  Building2,
  ClipboardCheck,
  FileSearch,
  LayoutDashboard,
  type LucideIcon,
  Radar,
} from "lucide-react";

export type NavBadge = "new" | "updated" | "soon";

export interface NavSubItem {
  id: string;
  title: string;
  url: string;
  icon?: LucideIcon;
  badge?: NavBadge;
  disabled?: boolean;
  newTab?: boolean;
}

interface NavItemBase {
  id: string;
  title: string;
  icon?: LucideIcon;
  badge?: NavBadge;
  disabled?: boolean;
  newTab?: boolean;
}

export interface NavMainLinkItem extends NavItemBase {
  url: string;
  subItems?: never;
}

export interface NavMainParentItem extends NavItemBase {
  subItems: NavSubItem[];
}

export type NavMainItem = NavMainLinkItem | NavMainParentItem;

export interface NavGroup {
  id: number;
  label?: string;
  items: NavMainItem[];
}

export const sidebarItems: NavGroup[] = [
  {
    id: 1,
    label: "TrialGuard",
    items: [
      {
        id: "overview",
        title: "Overview",
        url: "/dashboard/overview",
        icon: LayoutDashboard,
      },
      {
        id: "audit",
        title: "Audit Console",
        url: "/dashboard/audit",
        icon: FileSearch,
      },
      {
        id: "signals",
        title: "Signals Registry",
        url: "/dashboard/signals",
        icon: Radar,
      },
      {
        id: "review",
        title: "HITL Review Queue",
        url: "/dashboard/review",
        icon: ClipboardCheck,
      },
      {
        id: "sponsors",
        title: "Sponsor Credibility",
        url: "/dashboard/sponsors",
        icon: Building2,
      },
      {
        id: "memory",
        title: "Institutional Memory",
        url: "/dashboard/memory",
        icon: Brain,
      },
    ],
  },
];
