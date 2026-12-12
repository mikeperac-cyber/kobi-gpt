// The app's own UI languages (menus, buttons, onboarding), Turkish first. Not the buyer's language: storefronts,
// emails and quotes follow the target market (backend core/markets.py). Backend copy: app/models/auth.py UI_LANGUAGES.
// To add a language later: add it here and its JSON file to the resources in i18n/index.ts (the types then require it).
export const UI_LANGUAGES = ['tr', 'en'] as const
export type Lang = (typeof UI_LANGUAGES)[number]

export const isUiLanguage = (v: unknown): v is Lang => UI_LANGUAGES.includes(v as Lang)
