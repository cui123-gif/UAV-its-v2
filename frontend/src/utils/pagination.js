export const DEFAULT_PAGE_SIZE = 20
export const PAGE_SIZE_OPTIONS = [10, 20, 50, 100]

// 后端在传入 page/page_size 时返回分页信封，否则保持旧数组响应
export function normalizeListResponse(response) {
  if (Array.isArray(response)) {
    return {
      items: response,
      total: response.length,
      page: 1,
      pageSize: Math.max(response.length, DEFAULT_PAGE_SIZE),
      pages: response.length ? 1 : 0,
      paginated: false,
    }
  }
  return {
    items: response?.items || [],
    total: response?.total || 0,
    page: response?.page || 1,
    pageSize: response?.page_size || DEFAULT_PAGE_SIZE,
    pages: response?.pages || 0,
    paginated: true,
  }
}