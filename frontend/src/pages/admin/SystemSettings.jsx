import React, { useEffect, useState } from 'react';
import { KeyRound, ShieldCheck, MailCheck, ImagePlus, Upload } from 'lucide-react';
import Header from '../../components/Header';
import { adminAPI, productsAPI } from '../../services/api';

const SystemSettings = () => {
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState('');
  const [heroImageUrl, setHeroImageUrl] = useState('');
  const [approachImageUrl, setApproachImageUrl] = useState('');
  const [uploadingHeroImage, setUploadingHeroImage] = useState(false);
  const [uploadingApproachImage, setUploadingApproachImage] = useState(false);
  const [heroImageMessage, setHeroImageMessage] = useState('');
  const [approachImageMessage, setApproachImageMessage] = useState('');

  useEffect(() => {
    adminAPI.getSettings()
      .then((data) => { setSettings(data); setHeroImageUrl(data.hero_image_url || ''); setApproachImageUrl(data.approach_image_url || ''); })
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load system settings.'));
  }, []);

  const uploadSiteImage = async (event, updateSetting, setImageUrl, setUploading, setMessage, label) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(file.type)) {
      setMessage('Choose a JPG, PNG, WEBP, or GIF image.');
      event.target.value = '';
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setMessage('The image must be 5 MB or smaller.');
      event.target.value = '';
      return;
    }

    setUploading(true);
    setMessage('');
    try {
      const uploaded = await productsAPI.uploadImage(file);
      const saved = await updateSetting(uploaded.image_url);
      const savedUrl = saved.hero_image_url || saved.approach_image_url || uploaded.image_url;
      setImageUrl(savedUrl);
      setMessage(`${label} image updated.`);
    } catch (requestError) {
      setMessage(requestError.response?.data?.detail || `Could not upload the ${label.toLowerCase()} image. Please try again.`);
    } finally {
      setUploading(false);
      event.target.value = '';
    }
  };

  const handleHeroImageUpload = (event) => uploadSiteImage(event, adminAPI.updateHeroImage, setHeroImageUrl, setUploadingHeroImage, setHeroImageMessage, 'Homepage');
  const handleApproachImageUpload = (event) => uploadSiteImage(event, adminAPI.updateApproachImage, setApproachImageUrl, setUploadingApproachImage, setApproachImageMessage, 'Our Approach');

  return (
    <div className="admin-page-content">
      <Header title="System settings" />
      <div className="admin-body system-settings-page">
        {error && <p className="system-settings-error" role="alert">{error}</p>}

        <section className="system-settings-intro">
          <div className="system-settings-intro-copy">
            <span className="system-settings-intro-icon"><ShieldCheck size={22} aria-hidden="true" /></span>
            <div>
              <p className="system-settings-eyebrow">SECURITY &amp; ACCESS</p>
              <h2>Authentication configuration</h2>
              <p>Review authentication services and access roles. Credentials are managed through backend environment variables.</p>
            </div>
          </div>
          <div className="system-environment-badge"><span className="system-environment-dot" />Environment <strong>{settings?.app_environment || 'Loading'}</strong></div>
        </section>

        <section className="system-settings-section" aria-labelledby="auth-services-heading">
          <div className="system-settings-section-heading">
            <div><h2 id="auth-services-heading">Authentication services</h2><p>Configuration status only. Secret values are never returned by this page.</p></div>
          </div>
          <div className="system-service-grid">
            <article className="system-service-card">
              <span className="system-service-icon"><KeyRound size={20} aria-hidden="true" /></span>
              <div className="system-service-heading"><h3>JWT sessions</h3><span className="system-service-status is-ready">Active</span></div>
              <p>Access tokens use the application JWT and the user’s current database role.</p>
            </article>
            <article className="system-service-card">
              <span className="system-service-icon"><MailCheck size={20} aria-hidden="true" /></span>
              <div className="system-service-heading"><h3>Gmail SMTP</h3><span className={`system-service-status ${settings?.email_delivery_enabled ? 'is-ready' : 'is-pending'}`}>{settings ? settings.email_delivery_enabled ? 'Configured' : 'Not configured' : 'Checking'}</span></div>
              <p>Used for email verification and password recovery. SMTP credentials stay in backend environment settings.</p>
            </article>
            <article className="system-service-card">
              <span className="system-service-icon"><ShieldCheck size={20} aria-hidden="true" /></span>
              <div className="system-service-heading"><h3>Google OAuth</h3><span className={`system-service-status ${settings?.google_oauth_enabled ? 'is-ready' : 'is-pending'}`}>{settings ? settings.google_oauth_enabled ? 'Configured' : 'Not configured' : 'Checking'}</span></div>
              <p>Google identity tokens are verified on the backend. The OAuth client secret is never sent to the browser.</p>
            </article>
          </div>
        </section>

        {settings && <section className="system-settings-section system-roles-section" aria-labelledby="system-roles-heading">
          <div className="system-settings-section-heading">
            <div><h2 id="system-roles-heading">Roles and staff permissions</h2><p>Staff access is limited to permissions granted by an administrator.</p></div>
            <span className="system-role-count">{settings.staff_permissions.length} permissions</span>
          </div>
          <div className="system-role-list">
            <div className="system-role-summary"><span>Available roles</span><strong>{settings.role_names.join(' · ')}</strong></div>
            <div className="system-permission-grid">
              {settings.staff_permissions.map((key) => <div className="system-permission-item" key={key}><span className="system-permission-mark" aria-hidden="true">✓</span><strong>{key.replaceAll('_', ' ')}</strong></div>)}
            </div>
          </div>
        </section>}

        {settings && <section className="system-settings-section system-hero-image-section" aria-labelledby="hero-image-heading">
          <div className="system-settings-section-heading">
            <div><h2 id="hero-image-heading">Homepage hero image</h2><p>Upload the picture shown beside the storefront introduction.</p></div>
          </div>
          <div className="system-hero-image-layout">
            <div className="system-hero-preview">
              {heroImageUrl ? <img src={heroImageUrl} alt="Current CoffeeWeb homepage hero" /> : <div className="system-hero-empty"><ImagePlus size={25} aria-hidden="true" /><span>No homepage image uploaded</span></div>}
            </div>
            <div className="system-hero-upload-controls">
              <p>Use a JPG, PNG, WEBP, or GIF image up to 5 MB. The uploaded image is saved to the backend and shown to all storefront visitors.</p>
              <label className={`system-hero-upload-button${uploadingHeroImage ? ' is-uploading' : ''}`}>
                <Upload size={16} aria-hidden="true" />{uploadingHeroImage ? 'Uploading image…' : heroImageUrl ? 'Replace homepage image' : 'Upload homepage image'}
                <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" onChange={handleHeroImageUpload} disabled={uploadingHeroImage} />
              </label>
              {heroImageMessage && <p className="system-hero-image-message" role="status">{heroImageMessage}</p>}
            </div>
          </div>
        </section>}

        {settings && <section className="system-settings-section system-hero-image-section" aria-labelledby="approach-image-heading">
          <div className="system-settings-section-heading">
            <div><h2 id="approach-image-heading">Our Approach image</h2><p>Upload the picture shown in the “Good coffee. Made with care.” section.</p></div>
          </div>
          <div className="system-hero-image-layout">
            <div className="system-hero-preview">
              {approachImageUrl ? <img src={approachImageUrl} alt="Current Our Approach section image" /> : <div className="system-hero-empty"><ImagePlus size={25} aria-hidden="true" /><span>No Approach image uploaded</span></div>}
            </div>
            <div className="system-hero-upload-controls">
              <p>Use a JPG, PNG, WEBP, or GIF image up to 5 MB. The uploaded picture will appear in the storefront Approach section.</p>
              <label className={`system-hero-upload-button${uploadingApproachImage ? ' is-uploading' : ''}`}>
                <Upload size={16} aria-hidden="true" />{uploadingApproachImage ? 'Uploading image…' : approachImageUrl ? 'Replace Approach image' : 'Upload Approach image'}
                <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" onChange={handleApproachImageUpload} disabled={uploadingApproachImage} />
              </label>
              {approachImageMessage && <p className="system-hero-image-message" role="status">{approachImageMessage}</p>}
            </div>
          </div>
        </section>}
      </div>
    </div>
  );
};

export default SystemSettings;
