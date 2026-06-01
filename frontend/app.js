// Detect if we are running locally or in production (Vercel)
const API_BASE_URL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? 'http://localhost:8000'
  : 'https://<YOUR_RAILWAY_URL>'; // Replace this with your actual Railway URL once generated

document.addEventListener('DOMContentLoaded', async () => {
  // Fetch locations
  try {
    const locRes = await fetch(`${API_BASE_URL}/api/v1/locations`);
    if (locRes.ok) {
      const locData = await locRes.json();
      const datalist = document.getElementById('locations-list');
      locData.locations.forEach(loc => {
        const option = document.createElement('option');
        option.value = loc;
        datalist.appendChild(option);
      });
    }
  } catch (e) {
    console.error("Failed to fetch locations", e);
  }

  const ratingSlider = document.getElementById('min-rating');
  const ratingVal = document.getElementById('rating-val');
  
  ratingSlider.addEventListener('input', (e) => {
    ratingVal.textContent = parseFloat(e.target.value).toFixed(1) + '+';
  });

  const pills = document.querySelectorAll('.cuisine-pills .pill:not(.add-btn)');
  const cuisineInput = document.getElementById('cuisines');
  
  pills.forEach(pill => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('.cuisine-pills .pill:not(#add-cuisine-btn)').forEach(p => p.classList.remove('active'));
      pill.classList.add('active');
      cuisineInput.value = pill.textContent;
    });
  });

  const addCuisineBtn = document.getElementById('add-cuisine-btn');
  addCuisineBtn.addEventListener('click', () => {
    const customCuisine = prompt("Type a custom cuisine (e.g. Mexican, Sushi):");
    if (customCuisine && customCuisine.trim() !== '') {
      const newPill = document.createElement('span');
      newPill.className = 'pill active';
      newPill.textContent = customCuisine.trim();
      
      newPill.addEventListener('click', () => {
        document.querySelectorAll('.cuisine-pills .pill:not(#add-cuisine-btn)').forEach(p => p.classList.remove('active'));
        newPill.classList.add('active');
        cuisineInput.value = newPill.textContent;
      });

      document.querySelectorAll('.cuisine-pills .pill:not(#add-cuisine-btn)').forEach(p => p.classList.remove('active'));
      addCuisineBtn.parentNode.insertBefore(newPill, addCuisineBtn);
      cuisineInput.value = newPill.textContent;
    }
  });

  const form = document.getElementById('rec-form');
  const submitBtn = document.getElementById('submit-btn');
  
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    submitBtn.innerHTML = 'Analyzing Zomato Data...';
    submitBtn.style.opacity = '0.8';
    submitBtn.disabled = true;

    const location = document.getElementById('location').value;
    const budget = document.querySelector('input[name="budget"]:checked').value;
    const cuisine = document.getElementById('cuisines').value;
    const minRating = parseFloat(document.getElementById('min-rating').value);
    const additional = document.getElementById('additional').value;
    const topK = parseInt(document.getElementById('top-k').value);

    const payload = {
      location: location,
      budget: budget,
      cuisines: [cuisine],
      min_rating: minRating,
      additional_preferences: additional.split(',').map(s => s.trim()).filter(Boolean),
      top_k: topK
    };

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/recommendations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!response.ok) {
        let errMsg = 'Failed to fetch recommendations';
        try {
          const errData = await response.json();
          if (errData.detail && errData.detail.detail) {
            errMsg = errData.detail.detail;
          } else if (errData.detail) {
            errMsg = errData.detail;
          }
        } catch (e) {}
        throw new Error(errMsg);
      }

      const data = await response.json();
      renderResults(data, payload);
      
    } catch (error) {
      alert(error.message);
      submitBtn.innerHTML = 'Get Recommendations →';
      submitBtn.style.opacity = '1';
      submitBtn.disabled = false;
    }
  });
});

function renderResults(data, payload) {
  document.getElementById('home-view').style.display = 'none';
  document.getElementById('results-view').style.display = 'block';
  document.getElementById('body').classList.add('dark-mode');
  document.getElementById('back-btn').style.display = 'block';
  
  document.getElementById('summary-text').textContent = data.summary || "Top recommendations based on your preferences.";
  
  const resultsList = document.getElementById('results-list');
  resultsList.innerHTML = '';

  const images = [
    "https://images.unsplash.com/photo-1513104890138-7c749659a591?q=80&w=1000&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?q=80&w=1000&auto=format&fit=crop",
    "https://images.unsplash.com/photo-1473093295043-cdd812d0e601?q=80&w=1000&auto=format&fit=crop"
  ];

  data.recommendations.forEach((rec, index) => {
    const imgSrc = images[index % images.length];
    
    resultsList.innerHTML += `
      <div class="res-card">
        <div class="res-img" style="background-image: url('${imgSrc}')">
          <div class="rank-pill">Rank #${rec.rank}</div>
        </div>
        <div class="res-content">
          <div class="res-header">
            <div>
              <h2>${rec.name}</h2>
              <div class="res-meta">${rec.cuisines.join(', ')} • ₹${rec.estimated_cost} for two</div>
            </div>
            <div class="res-rating-box">${rec.rating.toFixed(1)} ★</div>
          </div>
          <div class="ai-block">
            <div class="ai-title">✨ Why we picked this</div>
            <p class="ai-desc">${rec.explanation}</p>
          </div>
        </div>
      </div>
    `;
  });

  window.scrollTo({ top: 0, behavior: 'smooth' });
}
