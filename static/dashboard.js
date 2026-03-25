// static/dashboard.js

// Ждем загрузки DOM
document.addEventListener('DOMContentLoaded', function() {
    // Получаем данные из data-атрибутов canvas
    const chartCanvas = document.getElementById('occupancyChart');
    
    if (chartCanvas) {
        const occupiedBeds = parseInt(chartCanvas.getAttribute('data-occupied') || 0);
        const freeBeds = parseInt(chartCanvas.getAttribute('data-free') || 0);
        
        // Создаем круговую диаграмму
        const ctx = chartCanvas.getContext('2d');
        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['Занято мест', 'Свободно мест'],
                datasets: [{
                    data: [occupiedBeds, freeBeds],
                    backgroundColor: ['#4361ee', '#4cc9f0'],
                    borderWidth: 0,
                    hoverOffset: 10
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            font: {
                                size: 12,
                                family: "'Inter', sans-serif"
                            },
                            padding: 15
                        }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const label = context.label || '';
                                const value = context.raw || 0;
                                const total = context.dataset.data.reduce((a, b) => a + b, 0);
                                const percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                                return `${label}: ${value} (${percentage}%)`;
                            }
                        }
                    }
                },
                cutout: '60%',
                animation: {
                    animateScale: true,
                    animateRotate: true
                }
            }
        });
    }
    
    // Анимация для карточек статистики
    const statCards = document.querySelectorAll('.stat-card');
    statCards.forEach(card => {
        card.addEventListener('mouseenter', function() {
            this.style.transform = 'translateY(-10px)';
        });
        card.addEventListener('mouseleave', function() {
            this.style.transform = 'translateY(0)';
        });
    });
});