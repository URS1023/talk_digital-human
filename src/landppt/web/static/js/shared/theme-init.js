(() => {
    'use strict';
    // Default to Luminous Glass light appearance; honor explicit dark choice before first paint.
    try {
        const saved = localStorage.getItem('landppt-theme');
        document.documentElement.dataset.theme = saved === 'dark' ? 'dark' : 'light';
    } catch (error) {
        document.documentElement.dataset.theme = 'light';
    }
})();
