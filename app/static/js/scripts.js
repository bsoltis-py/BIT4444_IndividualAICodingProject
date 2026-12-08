/*!
* Start Bootstrap - Business Casual v7.0.9 (https://startbootstrap.com/theme/business-casual)
* Copyright 2013-2023 Start Bootstrap
* Licensed under MIT (https://github.com/StartBootstrap/startbootstrap-business-casual/blob/master/LICENSE)
*/
// Highlights current date on contact page
window.addEventListener('DOMContentLoaded', event => {
    const listHoursArray = document.body.querySelectorAll('.list-hours li');
    const today = listHoursArray[new Date().getDay()];
    if (today) {
        today.classList.add('today');
    }

    document.querySelectorAll('.toast').forEach(toastElement => {
        bootstrap.Toast.getOrCreateInstance(toastElement).show();
    });
})
