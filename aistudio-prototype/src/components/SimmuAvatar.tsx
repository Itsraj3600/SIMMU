import React from 'react';

interface SimmuAvatarProps {
  size?: 'xs' | 'sm' | 'md' | 'lg';
  speaking?: boolean;
}

const SIZE_MAP = {
  xs: 'w-6 h-6',
  sm: 'w-8 h-8',
  md: 'w-10 h-10',
  lg: 'w-14 h-14',
};

export const SimmuAvatar: React.FC<SimmuAvatarProps> = ({ size = 'sm', speaking = false }) => {
  return (
    <div
      className={`${SIZE_MAP[size]} relative shrink-0 rounded-full flex items-center justify-center overflow-hidden border`}
      style={{
        background:
          'radial-gradient(circle at 32% 28%, var(--simmu-accent-soft) 0%, #141720 62%, #090B0F 100%)',
        borderColor: speaking ? 'var(--simmu-accent-border)' : 'var(--simmu-border-strong)',
      }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 32 32"
        className="w-[62%] h-[62%]"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M16 4.5C17.4 10.6 21.4 14.6 27.5 16C21.4 17.4 17.4 21.4 16 27.5C14.6 21.4 10.6 17.4 4.5 16C10.6 14.6 14.6 10.6 16 4.5Z"
          fill="var(--simmu-accent)"
          fillOpacity={speaking ? '1' : '0.92'}
        />
        <circle cx="16" cy="16" r="2.2" fill="var(--simmu-bg)" />
      </svg>
    </div>
  );
};
