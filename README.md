# read-letters

I created this project to transcribe & display letters my parents sent to each other.  I first scanned the letters, which were written in cursive and hard to read.  This project transcribes the letters, then adds them all into a document.

There are two major steps to this project:

1. Extract the text from scanned images
1. Create Markdown and PDF documents with the images and transcriptions

## Prerequisites

* Create a [Computer Vision resource](https://portal.azure.com/#create/Microsoft.CognitiveServicesComputerVision) in the Azure portal to get your key and endpoint. After it deploys, click **Go to resource**.

    * You will need the key and endpoint from the resource you create to connect your application to the Computer Vision service. Add your key and endpoint as environment variables as shown below.
    * You can use the free pricing tier (`F0`) to try the service, and upgrade later to a paid tier for production. 

* Create the following environment variables to be accessed when you run the Python script:
    * `COMPUTER_VISION_ENDPOINT` - the endpoint you created from the OCR Quickstart
    * `COMPUTER_VISION_SUBSCRIPTION_KEY` - the key you created from the OCR Quickstart

* Install the following libraries for `read-letters.py`:

    ```console
    pip install --upgrade azure-cognitiveservices-vision-computervision
    pip install pillow
    pip install PyGithub  
    ```

* Install the following libraries for `create-doc.py`:

    ```console
    python -m pip install "reportlab>=4"
    ```

## Extract text from images

First, run `read-letters.py` to read the text from the images. This creates a .txt file for each image file in the given directory.

You may want to then read the .txt files and fix any errors. For my parent's letters, it gets around 60% right, so it still needs some manual editing.

## Create a document

Once you have extracted text, run `python create-doc.py` to create `letters.md` and `letters.pdf`. Microsoft Word, Office, and external PDF converters are not required.

The Markdown contains a heading, image, and transcription for each letter page. Image links are relative to the Markdown file, so keep the images with it when sharing. The PDF places each image and its transcription side by side, with long transcriptions continuing onto additional pages.

The script defaults to the `letters` folder beside the script and writes output to the current directory. Change `img_path`, `title`, `century`, and `docname` in the **USER INPUT** section as needed. Set `docname` to a `.md` filename; the PDF uses the same base name. Each image must have a matching UTF-8 `.txt` transcription in the same folder. Missing files and invalid image names raise errors rather than silently skipping letters.

`create-doc.py` assumes the following format for each image:

yy-mm-dd-who-p-where.jpg (or .png or .jpeg) where:

* yy-mm-dd: year, month, day
* who: Who the letter is from
* p: Page number
* where: Where the letter was sent from

For example: 54-01-11-dad-1-richmond.jpg
(This format helps create a natural sort order)

The scanner format `yy-mm-dd-who-where_0001.png`, such as `53-12-15-mom-richmond_0001.png`, is also supported. Images are processed recursively in relative-path order.

The script reads this information to form the heading for each image.  If you change the format of these files, change the script section that puts together a heading as well.

If you have some other way you want to sort your images, use that in the name instead.  But then make sure to modify the heading variable in the script to reflect what the name means.  

