// Coloured badge naming which calculator tool the agent invoked for an answer.
import React from 'react';

interface ToolBadgeProps {
  tool: string;
}

const toolInfo: Record<string, { emoji: string; label: string; color: string }> = {
  calculate_net_salary: {
    emoji: '💶',
    label: 'Net Salary',
    color: 'bg-green-100 text-green-800',
  },
  calculate_rent_affordability: {
    emoji: '🏠',
    label: 'Rent Affordability',
    color: 'bg-blue-100 text-blue-800',
  },
  estimate_monthly_budget: {
    emoji: '📊',
    label: 'Monthly Budget',
    color: 'bg-purple-100 text-purple-800',
  },
};

export default function ToolBadge({ tool }: ToolBadgeProps) {
  const info =
    toolInfo[tool] || { emoji: '🔧', label: tool, color: 'bg-gray-100 text-gray-800' };
  return (
    <span
      className={`inline-flex items-center space-x-1 px-2 py-1 rounded text-xs font-medium ${info.color}`}
    >
      <span>{info.emoji}</span>
      <span>{info.label}</span>
    </span>
  );
}
