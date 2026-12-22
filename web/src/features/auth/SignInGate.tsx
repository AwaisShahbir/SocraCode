import React from 'react';

interface SignInGateProps {
  title: string;
  text: string;
  onOpenAuth: (mode: 'login' | 'register') => void;
}

/** Full-page message for areas that need an account. Says why, and offers the way in. */
export const SignInGate: React.FC<SignInGateProps> = ({ title, text, onOpenAuth }) => (
  <div className="gate">
    <h1>{title}</h1>
    <p>{text}</p>
    <div className="row">
      <button type="button" className="btn btn-primary btn-large" onClick={() => onOpenAuth('login')}>
        Sign in
      </button>
      <button type="button" className="btn btn-large" onClick={() => onOpenAuth('register')}>
        Create account
      </button>
    </div>
  </div>
);
