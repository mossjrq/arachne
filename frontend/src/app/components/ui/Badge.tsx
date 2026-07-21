interface BadgeProps {
  children: React.ReactNode;
  variant?: 'default' | 'success' | 'error' | 'warning' | 'info';
  size?: 'sm' | 'md';
  glow?: boolean;
}

export default function Badge({ children, variant = 'default', size = 'sm', glow = false }: BadgeProps) {
  const variantStyles = {
    default: 'bg-gray-700 text-gray-300 border-gray-600',
    success: 'bg-green-500/20 text-green-300 border-green-500/30',
    error: 'bg-red-500/20 text-red-300 border-red-500/30',
    warning: 'bg-orange-500/20 text-orange-300 border-orange-500/30',
    info: 'bg-blue-500/20 text-blue-300 border-blue-500/30',
  };

  const glowStyles = {
    default: '',
    success: 'shadow-sm shadow-green-500/20',
    error: 'shadow-sm shadow-red-500/20',
    warning: 'shadow-sm shadow-orange-500/20',
    info: 'shadow-sm shadow-blue-500/20',
  };

  const sizeStyles = {
    sm: 'text-xs px-2 py-0.5',
    md: 'text-sm px-3 py-1',
  };

  return (
    <span
      className={`inline-flex items-center rounded border ${variantStyles[variant]} ${sizeStyles[size]} ${
        glow ? glowStyles[variant] : ''
      } transition-all`}
    >
      {children}
    </span>
  );
}
