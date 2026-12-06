import { createContext, useContext, useState } from 'react'

// Global filters set from the top bar (ward + date range). Pages read them with useFilters().
const FilterContext = createContext(null)

export const DATE_RANGES = [
  { days: 7, label: 'Last 7 Days' },
  { days: 30, label: 'Last 30 Days' },
  { days: 90, label: 'Last 90 Days' },
  { days: 365, label: 'Last 12 Months' },
]

export function FilterProvider({ children }) {
  const [ward, setWard] = useState('all')
  const [days, setDays] = useState(30)
  return <FilterContext.Provider value={{ ward, setWard, days, setDays }}>{children}</FilterContext.Provider>
}

export const useFilters = () => useContext(FilterContext)
