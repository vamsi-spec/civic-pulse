// Machine-learning helpers (phase B6.4). Live mode only: the models run on the server.
import { apiGet, apiPost, isLive } from './api'

export const classifyText = (text) => (isLive ? apiPost('/api/ml/classify/', { text }) : Promise.resolve(null))
export const getSlaRisk = (id) => (isLive ? apiGet(`/api/complaints/${encodeURIComponent(id)}/sla-risk/`) : Promise.resolve(null))
export const getMlEvaluation = () => (isLive ? apiGet('/api/ml/evaluation/') : Promise.resolve(null))
