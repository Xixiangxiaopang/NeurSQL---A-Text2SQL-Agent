/**
 * NeurSQL 前端配置文件
 * 
 * 使用说明：
 * 1. 部署到服务器时，请修改 API_BASE 为您的服务器地址
 * 2. 例如：API_BASE = 'https://your-domain.com/api'
 * 3. 本地开发时使用空字符串 '' 即可，会自动使用相对路径
 */

const FRONTEND_CONFIG = {
    API_BASE: '',
    
    API_ENDPOINTS: {
        QUERY: '/query/stream',
        HEALTH: '/health',
        CONFIG: '/config'
    }
};

if (typeof module !== 'undefined' && module.exports) {
    module.exports = FRONTEND_CONFIG;
}
