import { useQuery } from '@tanstack/react-query'

/** What the deployment chooses at start, served by nginx at /config.json (public/config.json in development). */
export interface DeploymentConfig {
  buyMeACoffee?: string
  contactUrl?: string
}

async function readConfig(): Promise<DeploymentConfig> {
  try {
    const response = await fetch('/config.json')
    if (!response.ok) return {}
    return (await response.json()) as DeploymentConfig
  } catch {
    return {}
  }
}

/** The deployment's choices; empty until they are read, and when they cannot be. */
export function useDeploymentConfig(): DeploymentConfig {
  const { data } = useQuery({ queryKey: ['config'], queryFn: readConfig, staleTime: Infinity })
  return data ?? {}
}

/** Where to reach the team: a web address the deployment gives (CONTACT_URL), or nothing. Anything but http(s) is ignored. */
export function useContactUrl(): string | undefined {
  const url = useDeploymentConfig().contactUrl?.trim()
  return url && /^https?:\/\//i.test(url) ? url : undefined
}
