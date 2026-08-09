from django.utils.cache import add_never_cache_headers

class SecurityNoCacheMiddleware:
    """
    Middleware that enforces strict anti-caching headers on all authenticated pages
    and security endpoints to prevent browser back-button access after logout.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        
        # Enforce no-cache for logged in users or auth endpoints
        if request.user.is_authenticated or request.path in ['/logout/', '/login/', '/register/']:
            add_never_cache_headers(response)
            response['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0, private'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
            
        return response
