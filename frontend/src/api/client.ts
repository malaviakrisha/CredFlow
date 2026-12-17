import axios from 'axios'

// Base Axios instance — all API calls go through here
// withCredentials sends the HttpOnly session cookie automatically
const apiClient = axios.create({
  baseURL: 'http://localhost:8000/api/v1',
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Response interceptor: unwrap data or throw structured error
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || ''
    const isAuthEndpoint = url.includes('/auth/')
    const isAuthPage =
      typeof window !== 'undefined' &&
      (window.location.pathname === '/login' || window.location.pathname === '/register')

    if (error.response?.status === 401 && !isAuthEndpoint && !isAuthPage) {
      // Redirect to login on session expiry for protected resources
      window.location.href = '/login'
    }
    return Promise.reject(error)
  },
)

export default apiClient

