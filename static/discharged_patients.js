// static/discharged_patients.js

// Функция для отрисовки графика выписок по месяцам
function renderMonthlyChart(monthlyLabels, monthlyData) {
    const canvas = document.getElementById('monthlyChart');
    if (!canvas || monthlyLabels.length === 0) return;
    
    const ctx = canvas.getContext('2d');
    new Chart(ctx, {
        type: 'line',
        data: {
            labels: monthlyLabels,
            datasets: [{
                label: 'Количество выписанных пациентов',
                data: monthlyData,
                backgroundColor: 'rgba(67, 97, 238, 0.2)',
                borderColor: '#4361ee',
                borderWidth: 2,
                tension: 0.3,
                fill: true,
                pointBackgroundColor: '#4361ee',
                pointBorderColor: '#fff',
                pointRadius: 5,
                pointHoverRadius: 7
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    position: 'top'
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return 'Выписано: ' + context.raw + ' пациентов';
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        stepSize: 1
                    },
                    title: {
                        display: true,
                        text: 'Количество пациентов'
                    }
                },
                x: {
                    title: {
                        display: true,
                        text: 'Месяц'
                    }
                }
            }
        }
    });
}

// Функция для отрисовки круговой диаграммы по отделениям
function renderDepartmentChart(deptLabels, deptData) {
    const canvas = document.getElementById('departmentChart');
    if (!canvas || deptLabels.length === 0) return;
    
    const ctx = canvas.getContext('2d');
    new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: deptLabels,
            datasets: [{
                data: deptData,
                backgroundColor: [
                    '#4361ee', '#4cc9f0', '#4895ef', '#3f37c9', 
                    '#f72585', '#b5179e', '#560bad', '#7209b7'
                ],
                borderWidth: 0,
                hoverOffset: 10
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    position: 'right',
                    labels: {
                        font: {
                            size: 11
                        }
                    }
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            const label = context.label || '';
                            const value = context.raw || 0;
                            let total = 0;
                            for (let i = 0; i < context.dataset.data.length; i++) {
                                total += context.dataset.data[i];
                            }
                            const percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                            return label + ': ' + value + ' (' + percentage + '%)';
                        }
                    }
                }
            }
        }
    });
}