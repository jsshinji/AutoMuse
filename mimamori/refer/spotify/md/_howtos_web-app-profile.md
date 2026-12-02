# Display your Spotify profile data in a web app

This guide creates a simple client-side application that uses the Spotify Web API to get user profile data. We'll show both TypeScript and JavaScript code snippets, make sure to use the code that is correct for your application.

External applications can use the Spotify Web API to retrieve Spotify content, such as song data, album data and playlists. However, in order to access user-related data with the Spotify Web API, an application must be authorized by the user to access that particular information.

## Prerequisites

To work through this guide you'll need:

* A [Node.js LTS](https://nodejs.org/en/) environment or later.
* [npm](https://docs.npmjs.com/) version 7 or later
* A [Spotify account](https://accounts.spotify.com/)

## Set up your account

Login to the [Spotify Developer Dashboard](/dashboard). If necessary, accept the latest [Developer Terms of Service](/terms) to complete your account set up.

## Creating a Spotify app

We will need to register a new app to generate valid credentials - we'll use these credentials later to perform API calls. Follow the [apps guide](/documentation/web-api/concepts/apps) to learn how to create an app and generate the necessary credentials.

Once you've created your app, make a note of your `client_id`.

## Creating a new project

This app uses [Vite](https://vitejs.dev/) as a development server.
We'll scaffold a new project with the Vite `create` command and use their default template to give us a basic app:

TypeScript

JavaScript

`1

npm create vite@latest spotify-profile-demo -- --template vanilla-ts`

Select `y` when it prompts you to install Vite.

Change directory to the new app directory that Vite just created and start the development server:

`1

cd spotify-profile-demo

2

npm install

3

npm run dev`

The default Vite template creates some files that we won't need for this demo, so you can delete all of the files in `./src/` and `./public/`

### Creating the user interface

This demo is going to be a single page application that runs entirely in the browser. We're going to replace the provided `index.html` file with a simple HTML page that constitutes the user interface to display the user's profile data.

Start by deleting the content of the `index.html` file and replacing it with a `html` and `head` tag that references a TypeScript/JavaScript file (`src/script.ts`, or `src/script.js`, we'll create this file later).

TypeScript

JavaScript

`` 1

<!DOCTYPE html>

2

<html lang="en">

3

<head>

4

<meta charset="utf-8">

5

<title>My Spotify Profile</title>

6

<script src="src/script.ts" type="module"></script>

7

</head>

8

<body>

910

</body>

11

</html>

1213

<!-- Note- We're referring directly to the TypeScript file,

14

and we're using the `type="module"` attribute.

15

Vite will transpile our TypeScript to JavaScript

16

so that it can run in the browser. --> ``

Inside the `body`, we'll add some markup to display the profile data:

`1

<h1>Display your Spotify profile data</h1>

23

<section id="profile">

4

<h2>Logged in as <span id="displayName"></span></h2>

5

<span id="avatar"></span>

6

<ul>

7

<li>User ID: <span id="id"></span></li>

8

<li>Email: <span id="email"></span></li>

9

<li>Spotify URI: <a id="uri" href="#"></a></li>

10

<li>Link: <a id="url" href="#"></a></li>

11

<li>Profile Image: <span id="imgUrl"></span></li>

12

</ul>

13

</section>`

Some elements in this block have `id` attributes. We'll use these to replace the element's text with the data we fetch from the Web API.

### Calling the Web API

We're going to use the Web API to get the user's profile data. We'll use the [authorization code flow with PKCE](/documentation/web-api/tutorials/code-pkce-flow) to get an access token, and then use that token to call the API.

### How it works

* When the page loads, we'll check if there is a code in the callback query string
* If we don't have a code, we'll redirect the user to the Spotify authorization page.
* Once the user authorizes the application, Spotify will redirect the user back to our application, and we'll read the code from the query string.
* We will use the code to request an access token from the Spotify token API
* We'll use the access token to call the Web API to get the user's profile data.
* We'll populate the user interface with the user's profile data.

Create a `src/script.ts` or `src/script.js` file and add the following code:

TypeScript

JavaScript

`1

const clientId = "your-client-id-here"; // Replace with your client id

2

const code = undefined;

34

if (!code) {

5

redirectToAuthCodeFlow(clientId);

6

} else {

7

const accessToken = await getAccessToken(clientId, code);

8

const profile = await fetchProfile(accessToken);

9

populateUI(profile);

10

}

1112

async function redirectToAuthCodeFlow(clientId: string) {

13

// TODO: Redirect to Spotify authorization page

14

}

1516

async function getAccessToken(clientId: string, code: string) {

17

// TODO: Get access token for code

18

}

1920

async function fetchProfile(token: string): Promise<any> {

21

// TODO: Call Web API

22

}

2324

function populateUI(profile: any) {

25

// TODO: Update UI with profile data

26

}`

This is the outline of our application.

On the first line there is a `clientId` variable - you'll need to set this variable to the `client_id` of the Spotify app you created earlier.

The code now needs to be updated to redirect the user to the Spotify authorization page. To do this, let's write the `redirectToAuthCodeFlow` function:

TypeScript

JavaScript

`` 1

export async function redirectToAuthCodeFlow(clientId: string) {

2

const verifier = generateCodeVerifier(128);

3

const challenge = await generateCodeChallenge(verifier);

45

localStorage.setItem("verifier", verifier);

67

const params = new URLSearchParams();

8

params.append("client_id", clientId);

9

params.append("response_type", "code");

10

params.append("redirect_uri", "http://127.0.0.1:5173/callback");

11

params.append("scope", "user-read-private user-read-email");

12

params.append("code_challenge_method", "S256");

13

params.append("code_challenge", challenge);

1415

document.location = `https://accounts.spotify.com/authorize?${params.toString()}`;

16

}

1718

function generateCodeVerifier(length: number) {

19

let text = '';

20

let possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

2122

for (let i = 0; i < length; i++) {

23

text += possible.charAt(Math.floor(Math.random() * possible.length));

24

}

25

return text;

26

}

2728

async function generateCodeChallenge(codeVerifier: string) {

29

const data = new TextEncoder().encode(codeVerifier);

30

const digest = await window.crypto.subtle.digest('SHA-256', data);

31

return btoa(String.fromCharCode.apply(null, [...new Uint8Array(digest)]))

32

.replace(/\+/g, '-')

33

.replace(/\//g, '_')

34

.replace(/=+$/, '');

35

} ``

In this function, a new `URLSearchParams` object is created, and we add the `client_id`, `response_type`, `redirect_uri` and `scope` parameters to it. The scope parameter is a [list of permissions](/documentation/web-api/concepts/scopes) that we're requesting from the user. In this case, we're requesting the `user-read-private` and `user-read-email` scopes - these are the scopes that allow us to fetch the user's profile data.

The `redirect_uri` parameter is the URL that Spotify will redirect the user back to after they've authorized the application. In this case, we're using a URL that points to our local Vite dev server.

*You need to make sure this URL is listed in the Redirect URIs section of your Spotify Application Settings in your Developer Dashboard.*

![Edit settings to add your Redirect URI to your app](https://developer-assets.spotifycdn.com/images/documentation/web-api/add-redirect-uri.png)

You will also notice that we are generating [PKCE verifier and challenge data](/documentation/web-api/tutorials/code-pkce-flow), we're using this to verify that our request is authentic. We're using local storage to store the verifier data, which works like a password for the token exchange process.

To prevent the user from being stuck in a redirect loop when they authenticate, we need to check if the callback contains a `code` parameter. To do this, the first three lines of code in the file are modified like this:

`1

const clientId = "your_client_id";

2

const params = new URLSearchParams(window.location.search);

3

const code = params.get("code");

45

if (!code) {

6

redirectToAuthCodeFlow(clientId);

7

} else {

8

const accessToken = await getAccessToken(clientId, code);

9

const profile = await fetchProfile(accessToken);

10

populateUI(profile);

11

}`

In order to make sure that the token exchange works, we need to write the `getAccessToken` function.

TypeScript

JavaScript

`1

export async function getAccessToken(clientId: string, code: string): Promise<string> {

2

const verifier = localStorage.getItem("verifier");

34

const params = new URLSearchParams();

5

params.append("client_id", clientId);

6

params.append("grant_type", "authorization_code");

7

params.append("code", code);

8

params.append("redirect_uri", "http://127.0.0.1:5173/callback");

9

params.append("code_verifier", verifier!);

1011

const result = await fetch("https://accounts.spotify.com/api/token", {

12

method: "POST",

13

headers: { "Content-Type": "application/x-www-form-urlencoded" },

14

body: params

15

});

1617

const { access_token } = await result.json();

18

return access_token;

19

}`

In this function, we load the verifier from local storage and using both the code returned from the callback and the verifier to perform a POST to the Spotify token API. The API uses these two values to verify our request and it returns an access token.

Now, if we run `npm run dev`, and navigate to <http://127.0.0.1:5173> in a browser, we'll be redirected to the Spotify authorization page. If we authorize the application, we'll be redirected back to our application, but no data will be fetched and displayed.

To fix this, we need to update the `fetchProfile` function to call the Web API and get the profile data. Update the `fetchProfile` function:

TypeScript

JavaScript

`` 1

async function fetchProfile(token: string): Promise<any> {

2

const result = await fetch("https://api.spotify.com/v1/me", {

3

method: "GET", headers: { Authorization: `Bearer ${token}` }

4

});

56

return await result.json();

7

} ``

In this function, a call is made to `https://api.spotify.com/v1/me` using the browser's [Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API) to get the profile data. The `Authorization` header is set to `Bearer ${token}`, where `token` is the access token that we got from the `https://accounts.spotify.com/api/token` endpoint.

If we add a `console.log` statement to the calling code we can see the profile data that is returned from the API in the browser's console:

`1

} else {

2

const profile = await fetchProfile(token);

3

console.log(profile); // Profile data logs to console

4

...

5

}`

Finally, we need to update the `populateUI` function to display the profile data in the UI.
To do this, we'll use the DOM to find our HTML elements and update them with the profile data:

TypeScript

JavaScript

`1

function populateUI(profile: any) {

2

document.getElementById("displayName")!.innerText = profile.display_name;

3

if (profile.images[0]) {

4

const profileImage = new Image(200, 200);

5

profileImage.src = profile.images[0].url;

6

document.getElementById("avatar")!.appendChild(profileImage);

7

}

8

document.getElementById("id")!.innerText = profile.id;

9

document.getElementById("email")!.innerText = profile.email;

10

document.getElementById("uri")!.innerText = profile.uri;

11

document.getElementById("uri")!.setAttribute("href", profile.external_urls.spotify);

12

document.getElementById("url")!.innerText = profile.href;

13

document.getElementById("url")!.setAttribute("href", profile.href);

14

document.getElementById("imgUrl")!.innerText = profile.images[0]?.url ?? '(no profile image)';

15

}`

You can now run your code by running `npm run dev` in the terminal and navigating to `http://127.0.0.1:5173` in your browser.

![Your profile data will display as a heading with your name, show your avatar image and then list your profile details](https://developer-assets.spotifycdn.com/images/documentation/web-api/profile.png)

### Adding extra type safety for TypeScript developers

At the moment, even though we're using TypeScript, we don't have any type safety around the data being returned from the Web API. To improve this, we can create a `UserProfile` interface to describes the data that we expect to be returned from the API. Adding an interface will define the shape of the object that we're expecting, this will make using the data type-safe and will allow for type prompts while coding, making a more pleasant developer experience if you extend this project in future.

To do this, create a new file called `types.d.ts` in the `src` folder and add the following code:

`1

interface UserProfile {

2

country: string;

3

display_name: string;

4

email: string;

5

explicit_content: {

6

filter_enabled: boolean,

7

filter_locked: boolean

8

},

9

external_urls: { spotify: string; };

10

followers: { href: string; total: number; };

11

href: string;

12

id: string;

13

images: Image[];

14

product: string;

15

type: string;

16

uri: string;

17

}

1819

interface Image {

20

url: string;

21

height: number;

22

width: number;

23

}`

We can now update our calling code to expect these types:

`1

async function fetchProfile(token: string): Promise<UserProfile> {

2

// ...

3

}

45

function populateUI(profile: UserProfile) {

6

// ...

7

}`

You can view and fork the final code for this demo on GitHub: [Get User Profile Repository](https://github.com/spotify/web-api-examples/tree/master/get_user_profile).

## Footer

### Documentation

* [Web API](/documentation/web-api)
* [Web Playback SDK](/documentation/web-playback-sdk)
* [Ads API](/documentation/ads-api)
* [iOS](/documentation/ios)
* [Android](/documentation/android)
* [Embeds](/documentation/embeds)
* [Commercial Hardware](/documentation/commercial-hardware)

### Guidelines

* [Design](/documentation/design)
* [Accessibility](/documentation/accessibility)

### Community

* [News](/community)
* [Forum](https://community.spotify.com/t5/Spotify-for-Developers/bd-p/Spotify_Developer)

### Legal

* [Developer Terms](/terms)
* [Developer Policy](/policy)
* [Compliance Tips](/compliance-tips)
* [Third Party Licenses](/third-party-licenses)

[Legal](https://www.spotify.com/legal/end-user-agreement/)[Cookies](https://www.spotify.com/legal/cookies-policy/)© 2026 Spotify AB

We and [our partners](https://www.spotify.com/legal/cookies-vendor-list/) use cookies to personalize your experience, to show you ads based on your interests, and for measurement and analytics purposes. By using our website and services, you agree to our use of cookies as described in our [Cookie Policy.](https://www.spotify.com/legal/cookies-policy/)

![Company Logo](https://cdn.cookielaw.org/logos/static/ot_company_logo.png)

## Privacy Preference Center

When you visit any website, it may store or retrieve information on your browser, mostly in the form of cookies. This information might be about you, your preferences, or your device, and is mostly used to make the site work as you expect. The information does not usually identify you directly, but it can give you a more personalized web experience. Because we respect your right to privacy, you can choose not to allow some types of cookies. Click on the different category headings to learn more and change our default settings. Blocking some types of cookies may impact your experience of the site and the services we are able to offer.

[Cookie Policy](https://www.spotify.com/legal/cookies-policy/)

Allow All

### Manage Consent Preferences

#### Strictly Necessary Cookies

Always Active

These cookies are necessary for the service to function and cannot be switched off in our systems. They are usually only set in response to actions made by you which amount to a request for services, such as setting your privacy preferences, logging in or filling in forms. You can set your browser to block or alert you about these cookies, but some parts of the service will not then work.

#### First Party Functional Cookies

[x]   First Party Functional Cookies

These cookies enable us to provide enhanced functionality and personalisation. If you do not allow these cookies then some or all of these services may not function properly.

#### First Party Performance Cookies

[x]   First Party Performance Cookies

These cookies allow us to count visits and traffic sources so we can measure and improve the performance of our services. They help us to know which pages are the most and least popular and see how visitors move around the platform. If you do not allow these cookies we will not be able to monitor the performance of our services.

#### First Party Targeting Cookies

[x]    First Party Targeting Cookies

These cookies may be used to deliver targeted advertisements and to build a profile of your interests. If you do not allow these cookies you will still experience advertising but it will be less tailored to you.

#### Store and access information on a device

[x]   Store and access information on a device

Cookies, device or similar online identifiers together with other information (e.g. browser type and information, language, screen size, supported technologies, etc.) can be stored or read on your device to recognise it each time it connects to an app or to a website, for one or several of the purposes presented here.

#### Content Selection, Delivery, and Reporting

[x]   Content Selection, Delivery, and Reporting

These cookies are set by a range of social media services that we have added to the site to enable you to share our content with your friends and networks. They are capable of tracking your browser across other sites and building up a profile of your interests. This may impact the content and messages you see on other websites you visit. If you do not allow these cookies you may not be able to use or see these sharing tools.

#### Performance Cookies

[x]   Performance Cookies

These cookies gather data about how visitors use our services to enhance the performance of our services. For example, these cookies allow us to count visits and traffic sources so we can measure and improve the performance of our services. They help us to know which pages are the most and least popular and see how visitors interact with our services. If you do not allow these cookies we will not be able to monitor the performance of our services.

#### Targeting Cookies

[x]   Targeting Cookies

These cookies are used to deliver advertisements more relevant to you and your interests. They are also used to limit the number of times you see an advertisement as well as help measure the effectiveness of the advertising campaigns. They remember that you have visited a website and this information may be shared with other organisations such as advertisers. These cookies collect information about your browsing habits in order to make advertising relevant to you and your interests.

#### Match and combine data from other sources

[x]   Match and combine data from other sources

Information about your activity on this service may be matched and combined with other information relating to you and originating from various sources (for instance your activity on a separate online service, or your answers to a survey), in support of the purposes explained in this notice.

#### Creation and Use of Universal Identifiers

[x]   Creation and Use of Universal Identifiers

Where we have your email address, device ID, other contact details, or data accessed from your device, the following vendors may rely on your consent for this purpose in order to create a unique advertising identifier which is used for personalised advertising, measurement, and analytics subject to your choices below: The Trade Desk Inc. (EUID), LiveRamp (RampID), ID5 (ID5 ID), Google (PAIR ID).

Back Button

### Cookie List

Search Icon

Filter Icon

Clear

* [ ]  checkbox label label

Apply Cancel

Consent Leg.Interest

[ ]  checkbox label label

[ ]  checkbox label label

[ ]  checkbox label label

Confirm My Choices

[![Powered by Onetrust](https://cdn.cookielaw.org/logos/static/powered_by_logo.svg "Powered by OneTrust Opens in a new Tab")](https://www.onetrust.com/solutions/consent-and-preferences/?utm_source=cmp&utm_medium=cmpbanner)