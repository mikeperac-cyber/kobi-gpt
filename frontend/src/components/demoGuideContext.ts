import { createContext, useContext } from 'react'
import type { StepView } from './AgentSteps'

export type Watch = { acc: number; start: number | null }
type Ctx = { open: boolean; steps: StepView[]; report(s: StepView[]): void; watch: Watch; setWatch(w: Watch): void }
export const DemoGuideContext = createContext<Ctx>({ open: false, steps: [], report: () => {}, watch: { acc: 0, start: null }, setWatch: () => {} })
export const useDemoGuide = () => useContext(DemoGuideContext)
