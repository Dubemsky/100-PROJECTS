# Day 19 — CV Tailor

A web app built with `Flask` that rewrites your CV and writes a cover letter for one job ad using the Gemini API, then keeps track of the jobs you apply for.

1. Import your CV (PDF, Word or text file) or paste it in, and save it once
2. Paste a job ad and click **Tailor my CV** — you get a CV and a cover letter for that job
3. Every line of the new CV has to point back to a line of your real CV. Lines that don't are shown in red, and so is any number that isn't in the CV line it's based on. Fix or delete those before you send anything
4. Use the tabs to switch between the tailored CV, the cover letter and the job ad, and **Copy** to copy the one you're looking at
5. Click **Add to tracker** to log the job, then change its status (Saved, Applied, Interview, Offer, Rejected) and add notes as you go
6. Click a job in the tracker to open the CV and cover letter that were made for it

The check only proves each line points to a real line of your CV and that no new numbers appeared. It can't prove the wording is true, so always read the result yourself.

You need a free Gemini API key. Go to [Google AI Studio](https://aistudio.google.com), click **Get API key**, and save the key in a file called `api_key.txt` next to `main.py` (or set the `GEMINI_API_KEY` environment variable). The free tier has limits, and Google may use free-tier prompts to improve its products, so try it with a made-up CV first if you'd rather not send your real one. Your CV, key and tracker are saved in `my_cv.txt`, `api_key.txt` and `jobs.json` (these files are not pushed to GitHub). If Google stops supporting the model, change `MODEL` at the top of `main.py`.

## How to run

Make sure you've completed the [setup steps](../README.md#setup) in the root folder first, then:

```
python3 main.py
```
