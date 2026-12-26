export interface Health {
  status: 'healthy'
  application: 'PrintFlow'
  version: string
  environment: 'development' | 'production' | 'test'
}
