import React from 'react';

/** The SocraCode logo: an S made of the two code brackets < and >. Same drawing as public/favicon.svg. */
export const Logo: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <span className="logo">
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#2B5FD9" />
      <path
        d="M21.5 7 10.5 12.5 21.5 19.5 10.5 25"
        fill="none"
        stroke="#fff"
        strokeWidth="3.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
    <span>Socra<span className="logo-accent">Code</span></span>
  </span>
);
