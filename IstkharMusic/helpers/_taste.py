# ==============================================================================
# _taste.py - Autoplay ka dimaag: "abhi kis type ka gaana baj raha hai?"
# ==============================================================================
# User ka gaana dekhkar ye pehchanta hai: kaun sa artist, kaun si zubaan/country,
# kaun sa type (phonk, lofi, rap, sufi, sad, ...). Phir usi se milte-julte
# gaane dhoondhne ke search queries banata hai.
# Naya artist/country jodna ho to neeche GROUPS me ek line badhao:
#   zubaan|type1,type2|Artist 1;Artist 2;Artist 3
# ("-" = koi ek zubaan nahi). Same line ke artists ek dusre ke "related" hain.
# ==============================================================================

import random
import re
import unicodedata
from dataclasses import dataclass

LANG_WORD = {
    "hindi": "hindi", "punjabi": "punjabi", "bengali": "bengali", "urdu": "urdu",
    "pashto": "pashto", "tamil": "tamil", "telugu": "telugu", "kannada": "kannada",
    "malayalam": "malayalam", "marathi": "marathi", "gujarati": "gujarati",
    "bhojpuri": "bhojpuri", "haryanvi": "haryanvi", "nepali": "nepali",
    "sinhala": "sinhala", "arabic": "arabic", "persian": "persian",
    "turkish": "turkish", "korean": "korean", "japanese": "japanese",
    "chinese": "chinese", "indonesian": "indonesian", "malay": "malay",
    "filipino": "filipino opm", "thai": "thai", "vietnamese": "vietnamese",
    "russian": "russian", "spanish": "spanish", "portuguese": "brazilian",
    "french": "french", "german": "german", "italian": "italian",
    "african": "afrobeats", "english": "",
}

GROUPS = """
hindi|romantic,pop|Arijit Singh;Jubin Nautiyal;Atif Aslam;Darshan Raval;Armaan Malik;Sonu Nigam;Shreya Ghoshal;Neha Kakkar;B Praak;Mohit Chauhan;KK;Papon;Palak Muchhal;Tulsi Kumar;Stebin Ben;Vishal Mishra;Asees Kaur;Payal Dev;Rochak Kohli;Amaal Mallik;Sachet Tandon;Parampara Tandon;Ankit Tiwari;Shaan;Sunidhi Chauhan;Shilpa Rao;Sukhwinder Singh;Pritam;Mithoon;Amit Trivedi;Rahat Fateh Ali Khan;Ash King;Akhil Sachdeva;Yasser Desai;Javed Ali;Benny Dayal;Lucky Ali;Ayushmann Khurrana;Dhvani Bhanushali;Zahrah Khan
hindi|retro|Kishore Kumar;Mohammed Rafi;Lata Mangeshkar;Asha Bhosle;Mukesh;Manna Dey;Mahendra Kapoor;Talat Mahmood;Hemant Kumar;R D Burman;Kumar Sanu;Udit Narayan;Alka Yagnik;Abhijeet;Anuradha Paudwal;S P Balasubrahmanyam;Sadhana Sargam;Kavita Krishnamurthy;Jagjit Singh;Pankaj Udhas
hindi|rap,party|Badshah;Yo Yo Honey Singh;Honey Singh;Mika Singh;Tony Kakkar;Guru Randhawa;Raftaar;Divine;Emiway Bantai;KR$NA;Krsna;MC Stan;Seedhe Maut;Naezy;Fotty Seven;Ikka;MC Square;Hanumankind;Encore ABJ;Dino James;Brodha V;Rawal;Sikander Kahlon;Lil Golu
hindi|indie,acoustic|Anuv Jain;Prateek Kuhad;The Local Train;Ritviz;Jasleen Royal;Talwiinder;Zaeden;When Chai Met Toast;Kabir Cafe;Agnee;Euphoria;Indian Ocean;Parikrama;Rabbi Shergill;Raghu Dixit
hindi|devotional|Anuradha Paudwal;Anup Jalota;Hari Om Sharan;Lakhbir Singh Lakkha;Hansraj Raghuwanshi;Kailash Kher;Gulshan Kumar;Narendra Chanchal;Hariharan;Jubin Nautiyal
punjabi|pop,rap|Diljit Dosanjh;AP Dhillon;Sidhu Moose Wala;Karan Aujla;Amrit Maan;Jass Manak;Garry Sandhu;Ammy Virk;Sharry Mann;Babbu Maan;Gurdas Maan;Jazzy B;Hardy Sandhu;Jordan Sandhu;Gippy Grewal;Mankirt Aulakh;Kulwinder Billa;Satinder Sartaaj;Harbhajan Mann;Kaka;Shubh;Imran Khan;Cheema Y;Gur Sidhu;Nimrat Khaira;Sunanda Sharma;Afsana Khan;Navaan Sandhu;Prabh Gill;R Nait;Sajjan Adeeb;Jassie Gill;Millind Gaba;Bohemia;Gulab Sidhu;Gurnam Bhullar;Tarsem Jassar;Ranjit Bawa;Nachhatar Gill;Parmish Verma;Arjan Dhillon;Jasmine Sandlas;Sippy Gill;Ikky;Sultaan
punjabi|retro,folk|Surjit Bindrakhia;Kuldeep Manak;Amar Singh Chamkila;Gurdas Maan;Manmohan Waris;Hans Raj Hans;Sardool Sikander;Malkit Singh;Lehmber Hussainpuri;Daler Mehndi;Sukhwinder Singh;Surinder Shinda;Kamal Heer;Channi Singh
bengali|pop,band|Anupam Roy;Somlata Acharya Chowdhury;Nachiketa;Anjan Dutta;Lopamudra Mitra;Rupam Islam;Fossils;Chandrabindoo;Bhoomi;Cactus;Arnob;Habib Wahid;James;Shironamhin;Warfaze;Artcell;Minar Rahman;Tahsan;Nancy;Kona;Ayub Bachchu;Sabina Yasmin;Runa Laila;Andrew Kishore;Subir Nandi;Pritom Hasan;Tanveer Evan;Imran Mahmudul;Hridoy Khan;Jisan Khan Shuvo;Asif Akbar;Shreya Ghoshal;Arijit Singh;Ujjaini Mukherjee;Iman Chakraborty;Timir Biswas;Raj Barman;Bappa Lahiri;Jeet Gannguli;Anindya Chatterjee
bengali|retro,folk|Hemanta Mukherjee;Manna Dey;Kishore Kumar;Sandhya Mukhopadhyay;Shyamal Mitra;Arati Mukherjee;Asha Bhosle;Lata Mangeshkar;Lalon;Fakir Lalon Shah;Shah Abdul Karim;Hason Raja;Purna Das Baul;Parvathy Baul;Kartik Das Baul;Kangalini Sufia;Abbasuddin Ahmed
bengali|classical|Debabrata Biswas;Suchitra Mitra;Kanika Banerjee;Srikanta Acharya;Indrani Sen;Swagatalakshmi Dasgupta;Rezwana Choudhury Bannya;Hemanta Mukherjee;Firoza Begum;Feroza Begum;Kazi Nazrul Islam;Rabindranath Tagore
urdu|pop,rock|Atif Aslam;Rahat Fateh Ali Khan;Ali Zafar;Asim Azhar;Hasan Raheem;Ali Sethi;Shae Gill;Quratulain Balouch;Farhan Saeed;Momina Mustehsan;Junaid Jamshed;Sajjad Ali;Bilal Saeed;Shafqat Amanat Ali;Strings;Junoon;Ali Azmat;Call;Jal;Aaroh;Noori;Overload;Entity Paradigm;Sahir Ali Bagga;Humayun Khan;Goher Mumtaz;Zoe Viccaji;Natasha Baig;Umair Jaswal;Azaan Sami Khan;Aima Baig;Faakhir Mehmood;Kaifi Khalil;Zeb Bangash;Hadiqa Kiani;Mekaal Hasan Band;Arooj Aftab;Maanu;Shamoon Ismail;Danyal Zafar;Abrar ul Haq;Annural Khalid;Ayesha Omar
urdu|sufi|Nusrat Fateh Ali Khan;Abida Parveen;Sabri Brothers;Amjad Sabri;Fareed Ayaz;Abu Muhammad;Rahat Fateh Ali Khan;Shafqat Amanat Ali;Atif Aslam;Wadali Brothers;Sain Zahoor;Arif Lohar;Rizwan Muazzam Qawwal;Mehdi Hassan
urdu|ghazal,retro|Mehdi Hassan;Noor Jehan;Ghulam Ali;Nayyara Noor;Farida Khanum;Iqbal Bano;Tina Sani;Jagjit Singh;Pankaj Udhas;Begum Akhtar;Runa Laila;Munni Begum;Ahmed Rushdi;Nazia Hassan;Zoheb Hassan;Alamgir;Naseebo Lal;Reshma;Attaullah Khan Esakhelvi;Zahida Parveen
urdu|rap|Talha Anjum;Talhah Yunus;Young Stunners;Faris Shafi;Eva B;Bohemia;Roach Killa;Ali Gul Pir;Umair
pashto|folk,pop|Gul Panra;Karan Khan;Zeek Afridi;Rahim Shah;Hamayoon Khan;Nazia Iqbal;Sardar Ali Takkar;Hidayat Ullah;Farzana Naz;Ghazala Javed;Naghma;Khyal Muhammad;Shah Farooq;Haroon Bacha;Gulzar Alam
tamil|pop|A R Rahman;Anirudh Ravichander;Yuvan Shankar Raja;Harris Jayaraj;G V Prakash Kumar;D Imman;Sid Sriram;Ilaiyaraaja;S P Balasubrahmanyam;K S Chithra;Hariharan;Santhosh Narayanan;Shankar Mahadevan;Karthik;Haricharan;Vijay Antony;Sam C S;Dhanush;Chinmayi;Shreya Ghoshal;Andrea Jeremiah;Vijay Yesudas;Dhee;Ghibran;Leon James;Hiphop Tamizha;Thaman;Bombay Jayashri;Naresh Iyer;Jonita Gandhi;Pradeep Kumar;Gana Bala;Arivu
telugu|pop|Devi Sri Prasad;S Thaman;M M Keeravani;Anup Rubens;Sid Sriram;Armaan Malik;Anurag Kulkarni;Ramya Behara;Mangli;Rahul Sipligunj;Sunitha;Chinmayi;Shreya Ghoshal;Dhee;Geetha Madhuri;Revanth;Anirudh Ravichander;Hemachandra;Karthik;M M Manasi;Kaala Bhairava;Sri Krishna;Mickey J Meyer;Gopi Sundar;Ram Miriyala;Yazin Nizar;Haricharan;Mano
kannada|pop|Vijay Prakash;Sanjith Hegde;Arjun Janya;Rajesh Krishnan;Armaan Malik;Raghu Dixit;Vasuki Vaibhav;V Harikrishna;Charan Raj;Anuradha Bhat;Ravi Basrur;Sonu Nigam;Shreya Ghoshal
malayalam|pop|K J Yesudas;K S Chithra;Vineeth Sreenivasan;Sithara Krishnakumar;Shaan Rahman;Gopi Sundar;Vidyasagar;Bijibal;M Jayachandran;Haricharan;Hesham Abdul Wahab;Sushin Shyam;Vedan;Baby Jean;Thudwiser;Dabzee;Fejo;Job Kurian;Vijay Yesudas;Sooraj Santhosh;Shweta Mohan;Madhu Balakrishnan;Thaikkudam Bridge;Avial;Motherjane;Street Academics
marathi|pop|Ajay Atul;Shankar Mahadevan;Adarsh Shinde;Avadhoot Gupte;Jasraj Joshi;Vaishali Samant;Swapnil Bandodkar;Mugdha Vaishampayan;Sonu Nigam;Shreya Ghoshal;Anand Shinde;Milind Shinde;Rohit Raut;Hrishikesh Ranade;Bela Shende;Ajay Gogavale
gujarati|folk,pop|Kinjal Dave;Geeta Rabari;Aishwarya Majmudar;Parthiv Gohil;Arvind Vegda;Jignesh Kaviraj;Kirtidan Gadhvi;Falguni Pathak;Atul Purohit;Hemant Chauhan;Osman Mir;Rakesh Barot;Jignesh Barot;Vikram Thakor;Gaman Santhal;Alpa Patel;Urvashi Radadiya;Dhaval Domadiya;Bhoomi Trivedi;Sachin Jigar
bhojpuri|folk,pop|Pawan Singh;Khesari Lal Yadav;Dinesh Lal Yadav;Nirahua;Neelkamal Singh;Shilpi Raj;Arvind Akela Kallu;Ritesh Pandey;Samar Singh;Akshara Singh;Pramod Premi Yadav;Antra Singh Priyanka;Kalpana Patowary;Manoj Tiwari;Ankush Raja;Gunjan Singh;Alok Kumar;Awadhesh Premi Yadav;Ravi Kishan;Bharat Sharma Vyas
haryanvi|pop,folk|Sapna Choudhary;Renuka Panwar;Masoom Sharma;Diler Kharkiya;Ajay Hooda;Pranjal Dahiya;Raju Punjabi;Vishvajeet Choudhary;Amit Saini Rohtakiya;Ruchika Jangid;Sumit Goswami;Gulzaar Chhaniwala;Manjeet Panchal;Sonika Singh;Anjali Raghav;Shiva Choudhary;Mukesh Jaji;Nonu Rana
nepali|pop,folk|Narayan Gopal;Sajjan Raj Vaidya;Bipul Chettri;Yabesh Thapa;Pramod Kharel;Rajesh Payal Rai;Anju Panta;Swoopna Suman;Nabin K Bhattarai;Sugam Pokhrel;Trishna Gurung;Melina Rai;Albatross;1974 AD;Nepathya;Kutumba;Rohit John Chettri;Astha Raut;Shanti Shree Pariyar;Bishnu Majhi;Samir Shrestha;Anil Singh;Raju Pariyar;Pashupati Sharma;Deepak Bajracharya;Ani Choying Drolma;Sushant KC;Tanka Budathoki;Nima Rumba;Kali Prasad Baskota;Pasang Tamang
sinhala|pop,retro|Bathiya and Santhush;Yohani;Iraj;Umaria Sinhawansa;Kasun Kalhara;Sanuka Wickramasinghe;Victor Rathnayake;Amaradeva;Nanda Malini;Edward Jayakody;Clarence Wijewardena;Chitral Somapala;Nirosha Virajini;Dinesh Kanagaratnam;Shihan Mihiranga;Sashika Nisansala;Dhanith Sri;Thushara Joshap;Ridma Weerawardena;Wasthi;Jagath Wickramasinghe;Gunadasa Kapuge;Sunil Edirisinghe;Nelu Adhikari;Chamara Ranawaka;Chandana Liyanarachchi;T M Jayaratne;Rookantha Gunathilake
arabic|pop|Amr Diab;Nancy Ajram;Tamer Hosny;Mohamed Ramadan;Elissa;Fadel Shaker;Kadim Al Sahir;Saad Lamjarred;Cheb Khaled;Hussain Al Jassmi;Mohammed Assaf;Wael Kfoury;Najwa Karam;Haifa Wehbe;Assala;Sherine;Angham;Ahlam;Rashed Al Majed;Abdulmajeed Abdullah;Rabeh Saqer;Mohamed Hamaki;Wegz;Marwan Pablo;Cairokee;Mashrou Leila;Fairuz;Umm Kulthum;Abdel Halim Hafez;Mohamed Mounir;Mohammed Abdu;Ragheb Alama;Majida El Roumi;Samira Said;Latifa;Diana Haddad;Mohamed Fouad;Samo Zaen;Hassan Shakosh
arabic|devotional|Mishary Rashid;Maher Zain;Sami Yusuf;Hamza Namira;Humood AlKhudher;Omar Esa;Mesut Kurtis;Yusuf Islam;Ahmed Bukhatir;Zain Bhikha;Native Deen
persian|pop|Googoosh;Shadmehr Aghili;Ebi;Mohsen Yeganeh;Sasy;Hayedeh;Mohsen Chavoshi;Homayoun Shajarian;Sirvan Khosravi;Hamed Homayoun;Moein;Dariush;Mohammad Esfahani;Arash;Tataloo;Shayea;Reza Pishro;Hichkas;Sijal;Sogand;Rastaak;Ehsan Khaje Amiri;Benyamin;Leila Forouhar;Nasser Abdollahi;Reza Sadeghi;Mehdi Ahmadvand;Salar Aghili;Mohsen Namjoo
turkish|pop|Tarkan;Sezen Aksu;Sertab Erener;Kenan Dogulu;Hadise;Mabel Matiz;Ezhel;Sefo;Murda;Ceza;Gazapizm;Sagopa Kajmer;Ajda Pekkan;Baris Manco;Cem Karaca;Zeynep Bastik;Gulsen;Hande Yener;Kerimcan Durmaz;Mustafa Sandal;Buray;Ebru Gundes;Ibrahim Tatlises;Muslum Gurses;Orhan Gencebay;Emrah;Yildiz Tilbe;Sila;Hepsi;Murat Boz;Duman;Mor ve Otesi;maNga;Teoman;Edis;Gokhan Turkmen;Reynmen;Burak Yeter;Aleyna Tilki;Simge;Demet Akalin;Nazan Oncel;Ferdi Tayfur;Bulent Ersoy;Sibel Can;Mustafa Ceceli;Tuna Kiremitci;Haluk Levent;Ahmet Kaya;Irem Derici;Burcu Gunes;Ozan Dogulu;Pinhani;Yuksek Sadakat
korean|kpop|BTS;BLACKPINK;IU;TWICE;EXO;Stray Kids;NewJeans;SEVENTEEN;PSY;Taeyeon;Red Velvet;ITZY;aespa;ATEEZ;TXT;ENHYPEN;LE SSERAFIM;G I DLE;Big Bang;G Dragon;Taeyang;Jungkook;Jimin;Suga;J Hope;Lisa;Jennie;Rose;Jisoo;Zico;Crush;Heize;Paul Kim;Akmu;Epik High;Younha;Sunmi;Chungha;Hwasa;MAMAMOO;Super Junior;SHINee;Girls Generation;2NE1;Wonder Girls;Monsta X;GOT7;NCT;NCT 127;NCT Dream;ZEROBASEONE;Kep1er;IVE;STAYC;ILLIT;BABYMONSTER;Jay Park;Baekhyun;Zion T;Hyukoh;10cm;Bolbbalgan4;Davichi;Eric Nam;DPR Live;Jackson Wang;Jin
japanese|jpop|YOASOBI;Kenshi Yonezu;LiSA;Official HIGE DANdism;Ado;Hikaru Utada;King Gnu;Aimer;Fujii Kaze;Eve;Vaundy;Mrs GREEN APPLE;back number;RADWIMPS;ONE OK ROCK;Perfume;BABYMETAL;X Japan;Yuuri;Zutomayo;Reol;Kana Boon;Spitz;Mr Children;Ayase;Gen Hoshino;Sakanaction;Aimyon;Yorushika;Creepy Nuts;Tuyu;Maximum the Hormone;Asian Kung Fu Generation;Superfly;Namie Amuro;Ayumi Hamasaki;Arashi;Hatsune Miku;DECO 27;Kikuo;Sekai no Owari;Kyary Pamyu Pamyu;Daoko;milet;Tatsuro Yamashita;Mariya Takeuchi;Miki Matsubara
chinese|cpop|Jay Chou;Jacky Cheung;Teresa Teng;JJ Lin;Eason Chan;G E M;Jolin Tsai;Faye Wong;Mayday;Wang Leehom;Joker Xue;Zhang Jie;Li Ronghao;Hebe Tien;S H E;Andy Lau;Leslie Cheung;Anita Mui;Sodagreen;Hins Cheung;Kris Wu;Lay Zhang;Zhou Shen;Hua Chenyu;Jam Hsiao;Khalil Fong;David Tao;Stefanie Sun;Namewee;Mao Buyi;Eric Chou;Cai Xukun;Jason Zhang;Coco Lee;Rene Liu;Tia Ray;Fish Leong;Wu Bai;Beyond;Na Ying;Yoga Lin;William Wei;Lu Han
indonesian|pop|Raisa;Tulus;Sheila on 7;Dewa 19;Noah;Ari Lasso;Afgan;Isyana Sarasvati;Rossa;Agnez Mo;Judika;Pamungkas;Hindia;Nadin Amizah;Rizky Febian;Lyodra;Tiara Andini;Andmesh Kamaleng;Juicy Luicy;Mahalini;Fiersa Besari;Ebiet G Ade;Peterpan;Ungu;Slank;Padi;Kahitna;Gigi;Naff;Yovie Widianto;Armada;ST12;Wali Band;Radja;D Masiv;Last Child;Vierra;Geisha;Cakra Khan;Rhoma Irama;Denny Caknan;Guyon Waton;Happy Asmara;Nella Kharisma;Via Vallen;Ndarboy Genk;Didi Kempot;Tri Suaka;Ghea Indrawari;Kunto Aji;Efek Rumah Kaca;Bernadya;Yura Yunita
malay|pop|Siti Nurhaliza;Yuna;Hael Husaini;Faizal Tahir;Ziana Zain;Misha Omar;Ahmad Jais;Jaclyn Victor;Mawi;Hujan;Estranged;Forests;M Nasir;Search;Wings;Exists;Spring;Kristal;Wany Hasrita;Najwa Latif;Shila Amzah;Dayang Nurfaizah;Aina Abdul;Zee Avi;Alif Satar;Tomok;Aisyah Aziz;Anuar Zain;Ezad Lazim
filipino|opm|Sarah Geronimo;Moira dela Torre;Ben and Ben;Eraserheads;Rivermaya;Juan Karlos;SB19;Regine Velasquez;Gary Valenciano;Lea Salonga;Parokya ni Edgar;Up Dharma Down;December Avenue;Zack Tabudlo;Adie;Arthur Nery;Maki;Cup of Joe;Munimuni;IV of Spades;Shanti Dope;Gloc 9;Flow G;Skusta Clee;Hev Abi;KZ Tandingan;Jed Madela;Morissette;Janine Berdin;Nobita;This Band;Silent Sanctuary;Itchyworms;Bamboo;Ebe Dancel;Orange and Lemons;Sponge Cola;Callalily;Kamikazee;Rico Blanco;Yeng Constantino;Angeline Quinto;Nadine Lustre;BINI;ALAMAT;Dionela;Over October;Ogie Alcasid;Martin Nievera;Freddie Aguilar;Rey Valera;Basil Valdez;Aegis;Andrew E;Sharon Cuneta
thai|pop|Tilly Birds;Bodyslam;Palmy;Slot Machine;Potato;Bird Thongchai;Tata Young;Getsunova;Polycat;Three Man Down;Scrubb;Silly Fools;Clash;Big Ass;Ink Waruntorn;Musketeers;Lomosonic;Zom Marie;Tai Orathai;Pang Nakarin;Violette Wautier;Billkin;PP Krit;Lula;Atom Chanakan;Stamp Apiwat;Nont Tanont;Proxie;Ploychompoo;Lipta
vietnamese|vpop|Son Tung M TP;Hoang Thuy Linh;Den Vau;Amee;Binz;Justatee;Mono;Hieuthuhai;Tang Duy Tan;Erik;Noo Phuoc Thinh;My Tam;Dam Vinh Hung;Ho Ngoc Ha;Chi Pu;Vu Cat Tuong;Quang Hung MasterD;Phan Manh Quynh;Soobin Hoang Son;Bich Phuong;Hoa Minzy;Suboi;Karik;Rhymastic;Wowy;Low G;Dalab;Tlinh;MCK;Wren Evans;Grey D
russian|pop,rap|Zivert;Morgenshtern;Little Big;Dima Bilan;Zemfira;Kino;Basta;Noize MC;Oxxxymiron;T Fest;Miyagi;Scriptonite;Monetochka;Mari Kraimbrery;Artik and Asti;Max Korzh;Egor Kreed;Timati;Loboda;Polina Gagarina;Sergey Lazarev;Alla Pugacheva;Valery Meladze;Nyusha;Ani Lorak;Burito;Dora;Elka;Jony;Hammali and Navai;Mot;Rauf and Faik;Imanbek;Leningrad;Mumiy Troll;Nautilus Pompilius;Agatha Christie;Kipelov;DDT;Lube
spanish|latin|Bad Bunny;J Balvin;Shakira;Daddy Yankee;Karol G;Ozuna;Maluma;Luis Fonsi;Rosalia;Peso Pluma;Anuel AA;Rauw Alejandro;Enrique Iglesias;Ricky Martin;Marc Anthony;Becky G;Nicky Jam;Farruko;Myke Towers;Feid;Sech;Camilo;Manuel Turizo;Natti Natasha;Don Omar;Wisin y Yandel;Romeo Santos;Prince Royce;Juanes;Carlos Vives;Gloria Estefan;Natalia Lafourcade;Alejandro Sanz;Reik;CNCO;Mon Laferte;Quevedo;Bizarrap;Duki;Nicki Nicole;Trueno;Tini;Maria Becerra;Paulo Londra;Cazzu;Aitana;Mora;Jhay Cortez;Eladio Carrion;Junior H;Fuerza Regida;Grupo Frontera;Natanael Cano;Eslabon Armado;Carin Leon;Christian Nodal;Los Tigres del Norte;Vicente Fernandez;Luis Miguel;Juan Gabriel;Jose Jose;Julio Iglesias;Chayanne;Thalia;Paulina Rubio;Belinda;RBD;Arcangel;De La Ghetto;Chencho Corleone;Justin Quiles;Plan B;Alexis y Fido
portuguese|pop|Anitta;Ludmilla;Luan Santana;Gusttavo Lima;Marilia Mendonca;Henrique e Juliano;Jorge e Mateus;Matheus e Kauan;Zeze Di Camargo e Luciano;Wesley Safadao;Alok;Vintage Culture;Kevinho;MC Kevin o Chris;MC Pedrinho;MC Ryan SP;MC Hariel;MC IG;MC Cabelinho;Matue;Djonga;Emicida;Racionais MCs;Projota;Pabllo Vittar;Ivete Sangalo;Claudia Leitte;Caetano Veloso;Gilberto Gil;Tom Jobim;Joao Gilberto;Elis Regina;Seu Jorge;Ana Castela;Lauana Prado;Maiara e Maraisa;Simone Mendes;Israel e Rodolffo;Bruno e Marrone;Thiaguinho;Pericles;Sorriso Maroto;Jota Quest;Skank;Legiao Urbana;Charlie Brown Jr;Nando Reis;Roberto Carlos;Chico Buarque;Djavan;Maria Bethania;Gal Costa;Marisa Monte
french|pop,rap|Stromae;Aya Nakamura;Indila;Angele;Jul;Ninho;PNL;Soprano;Maitre Gims;Gims;Dadju;Vitaa;Slimane;Louane;Zaz;Edith Piaf;Charles Aznavour;Serge Gainsbourg;Johnny Hallyday;Jacques Brel;Christophe Mae;Kendji Girac;M Pokora;Black M;Damso;Orelsan;Booba;Nekfeu;Kaaris;SCH;Gazo;Tiakola;Werenoi;Naps;Niska;Leto;Lacrim;David Guetta;Daft Punk;Christine and the Queens;Mylene Farmer;Celine Dion;Patrick Bruel;Francis Cabrel;Jean Jacques Goldman;Alizee;Clara Luciani;Lomepal;Juliette Armanet;Vianney;Julien Clerc;Michel Sardou
german|pop,rap|Rammstein;Helene Fischer;Nena;Kraftwerk;Tokio Hotel;Cro;Capital Bra;Apache 207;Mark Forster;Peter Fox;Seeed;Sido;Bushido;Kollegah;Farid Bang;Haftbefehl;Casper;Marteria;Max Giesinger;Namika;Andreas Bourani;Silbermond;Die Toten Hosen;Die Arzte;Zoe Wees;Sarah Connor;Nico Santos;Wincent Weiss;Luciano;Shindy;RAF Camora;Bonez MC;Ufo361;Samra;Ski Aggu;Roland Kaiser;Udo Lindenberg;Herbert Gronemeyer;Falco;Andrea Berg;Vanessa Mai;Mero;Loredana;Ayliva
italian|pop,rap|Maneskin;Laura Pausini;Eros Ramazzotti;Andrea Bocelli;Tiziano Ferro;Jovanotti;Vasco Rossi;Ligabue;Zucchero;Pino Daniele;Lucio Battisti;Fabrizio De Andre;Lucio Dalla;Francesco De Gregori;Gianna Nannini;Giorgia;Adriano Celentano;Renato Zero;Ultimo;Mahmood;Sfera Ebbasta;Lazza;Fedez;J Ax;Salmo;Marracash;Rkomi;Tananai;Annalisa;Alessandra Amoroso;Marco Mengoni;Cesare Cremonini;Nek;Max Pezzali;Biagio Antonacci;Negramaro;Subsonica;Litfiba;Giusy Ferreri;Noemi;Irama;Achille Lauro;Ernia;Geolier;Tedua;Capo Plaza;Gue Pequeno;Clementino
african|afrobeats|Burna Boy;Wizkid;Davido;Tems;Rema;Asake;Ayra Starr;CKay;Fireboy DML;Omah Lay;Tiwa Savage;Yemi Alade;Flavour;P Square;Psquare;2Baba;D Banj;Olamide;Phyno;Kizz Daniel;Joeboy;Mr Eazi;Runtown;Tekno;Mayorkun;Rudeboy;Simi;Adekunle Gold;Patoranking;Teni;Diamond Platnumz;Rayvanny;Harmonize;Ali Kiba;Nandy;Zuchu;Sauti Sol;Nyashinski;Bien;Khaligraph Jones;Sho Madjozi;Master KG;Black Coffee;Kabza De Small;DJ Maphorisa;Focalistic;Uncle Waffles;Tyla;Nasty C;Cassper Nyovest;Fally Ipupa;Koffi Olomide;Awilo Longomba;Ferre Gola;Innoss B;Werrason;Stonebwoy;Shatta Wale;Sarkodie;Black Sherif;King Promise;Kuami Eugene;Gyakie;Amaarae;Lojay;Victony;Bnxn;Oxlade;Ruger;Pheelz;Spyro;Libianca;Fela Kuti;Miriam Makeba;Salif Keita;Youssou N Dour;Angelique Kidjo;Oliver Mtukudzi;Lucky Dube;Hugh Masekela;Brenda Fassie
english|pop|Taylor Swift;Ed Sheeran;The Weeknd;Dua Lipa;Bruno Mars;Billie Eilish;Justin Bieber;Ariana Grande;Coldplay;Imagine Dragons;Maroon 5;Adele;Rihanna;Olivia Rodrigo;Harry Styles;Shawn Mendes;Charlie Puth;Sia;Katy Perry;Lady Gaga;Beyonce;Selena Gomez;Miley Cyrus;Sabrina Carpenter;Chappell Roan;Lizzo;Doja Cat;SZA;Lana Del Rey;Camila Cabello;Halsey;Demi Lovato;Sam Smith;Lewis Capaldi;Zayn;One Direction;Niall Horan;Louis Tomlinson;Liam Payne;Ellie Goulding;Jessie J;Meghan Trainor;Kelly Clarkson;Avril Lavigne;Britney Spears;Christina Aguilera;Backstreet Boys;NSYNC;Westlife;Boyzone;Michael Buble;John Legend;Alicia Keys;Jason Derulo;Sean Paul;Pitbull;Flo Rida;Black Eyed Peas;Jonas Brothers;Troye Sivan;Conan Gray;Gracie Abrams;Tate McRae;Benson Boone;Teddy Swims;Noah Kahan;Zach Bryan;Morgan Wallen;Luke Combs;Chris Stapleton;Glass Animals;Tame Impala;The 1975;Lorde;Florence and the Machine;Hozier;James Arthur;George Ezra;Rag n Bone Man;Passenger;Bastille;OneRepublic;Jason Mraz;John Mayer;Michael Jackson;Madonna;Prince;Whitney Houston;Mariah Carey;Elton John;Billy Joel;Stevie Wonder;Frank Sinatra;Elvis Presley;ABBA;Bee Gees;Phil Collins;George Michael;Cher;Tina Turner
english|rap|Eminem;Drake;Kendrick Lamar;Travis Scott;Juice WRLD;XXXTENTACION;J Cole;Kanye West;Jay Z;Lil Wayne;Nicki Minaj;Cardi B;50 Cent;Snoop Dogg;Dr Dre;2Pac;Tupac;The Notorious B I G;Post Malone;Lil Baby;Future;21 Savage;Metro Boomin;A$AP Rocky;Tyler the Creator;Megan Thee Stallion;Lil Uzi Vert;Playboi Carti;NF;Logic;Mac Miller;Pop Smoke;Polo G;Roddy Ricch;DaBaby;Migos;Lil Nas X;Central Cee;Dave;Stormzy;Skepta;Headie One;Digga D;Aitch;Jack Harlow;Ice Spice;Gunna;Young Thug;Lil Durk;Kodak Black;NBA YoungBoy;Don Toliver;Offset;Quavo;Ludacris;Nelly;Busta Rhymes;Missy Elliott;Method Man;Wu Tang Clan;Nas;Ice Cube;Outkast;Kid Cudi;Chance the Rapper;Joyner Lucas;Tory Lanez;Big Sean;Wiz Khalifa;Machine Gun Kelly;G Eazy;Russ;Hopsin;Tech N9ne;6ix9ine;Lil Tjay;Lil Peep;Trippie Redd;Ski Mask the Slump God;Denzel Curry;JID;Baby Keem;Brent Faiyaz;Bryson Tiller;PartyNextDoor
english|rock|Linkin Park;Metallica;Queen;The Beatles;Eagles;Pink Floyd;Nirvana;Guns N Roses;AC DC;Led Zeppelin;Rolling Stones;Green Day;Red Hot Chili Peppers;Foo Fighters;Pearl Jam;Radiohead;U2;The Killers;Fall Out Boy;Paramore;My Chemical Romance;Panic At The Disco;Twenty One Pilots;Arctic Monkeys;Muse;Oasis;The Cure;The Smiths;Depeche Mode;Iron Maiden;Black Sabbath;Deep Purple;Aerosmith;Bon Jovi;Def Leppard;Scorpions;Slipknot;System of a Down;Disturbed;Evanescence;Breaking Benjamin;Three Days Grace;Nickelback;Creed
english|edm|Alan Walker;Marshmello;Martin Garrix;Avicii;Calvin Harris;David Guetta;The Chainsmokers;Zedd;Skrillex;Diplo;Major Lazer;Tiesto;Steve Aoki;Hardwell;Armin van Buuren;Swedish House Mafia;Kygo;Alesso;Afrojack;Axwell Ingrosso;DJ Snake;Illenium;Seven Lions;Porter Robinson;Deadmau5;Eric Prydz;Above and Beyond;Galantis;Lost Frequencies;Robin Schulz;Felix Jaehn;Purple Disco Machine;Fred again;Peggy Gou;Fisher;Chris Lake;John Summit;Dom Dolla;Meduza;Gryffin;Said the Sky;Nicky Romero;Oliver Heldens;Don Diablo;Joel Corry;Jonas Blue;Clean Bandit;Disclosure;Rudimental;Sigala;KSHMR;R3HAB;Timmy Trumpet;Vini Vici;Tchami;Dillon Francis
-|phonk|Kordhell;DVRST;Hensonn;Interworld;Pharmacist;MoonDeity;Shadxwbxrn;Ghostface Playa;Sxmpra;Dxrk;Playaphonk;Ariis;Eternxlkz;Mythic;Zodivk;Kaito Shoma;Trxxshed;Ghostemane;Slowboy;Rxnnie
-|lofi|Jinsang;Nujabes;Idealism;Tomppabeats;Birocratic;SwuM;Kupla;Purrple Cat;Sleepy Fish;Potsu;Mama Aiuto;Roa;Lukrembo;Eevee;Sebastian Kamae;Chillhop Music;Lofi Girl
-|drill|Pop Smoke;Chief Keef;Fivio Foreign;Sheff G;Sleepy Hallow;Headie One;Digga D;Central Cee;K Trap;Unknown T;Russ Millions;Tion Wayne;Fredo;Dutchavelli;Loski;Skengdo and AM;Kay Flock;22Gz
"""

# Aam shabd jaise naam: inhe tabhi artist maanenge jab channel ka naam wahi ho
# ya title ke ek hisse me akela likha ho (warna galat pehchan hoti hai).
AMBIGUOUS = {
    "karma", "divine", "king", "bella", "dean", "logic", "eve", "james", "nancy", "kona",
    "cactus", "ruby", "mala", "latifa", "duman", "athena", "simge", "sila", "kolpa", "model",
    "call", "jal", "search", "wings", "spring", "exists", "kristal", "hujan", "forests",
    "estranged", "dave", "future", "common", "nas", "air", "justice", "phoenix", "camille",
    "anna", "madame", "shiva", "mina", "elisa", "lea", "juli", "nena", "cro", "sido",
    "train", "creed", "bastille", "passenger", "pink", "sia", "pitbull", "mono", "erik",
    "min", "jack", "rose", "lisa", "crush", "jin", "kaka", "shubh", "shaan", "strings",
    "beyond", "mayday", "russ", "fisher", "common", "lube", "kino", "leto", "dora", "elka",
    "jony", "mot", "spyro", "ruger", "simi", "teni", "bien", "ariis", "mythic", "dxrk",
    "eevee", "roa", "potsu", "fredo", "loski", "ultimo", "blanco", "mora", "feid", "sech",
}

LABELS = {
    "t series", "zee", "zee music company", "sony", "sony india", "saregama", "tips",
    "tips official", "speed", "venus", "times", "eros now", "yrf", "lahari", "think",
    "aditya", "mango", "sun tv", "volga videos", "gaana", "jiosaavn", "hungama",
    "desi melodies", "white hill", "geet mp3", "sagarika", "shemaroo", "ultra",
    "hybe labels", "jyp", "smtown", "sm town", "yg", "1thek", "stone", "mnet", "universal",
    "warner", "atlantic", "republic", "interscope", "columbia", "emi", "rca", "def jam",
    "island", "capitol", "youtube", "trap nation", "proximity", "nocopyrightsounds",
    "ncs", "monstercat", "lofi girl", "chillhop", "geo", "hum tv", "ary digital",
}

ALLOWABLE = ("remix", "slowed", "reverb", "8d", "mashup")
GENRE_ALLOW = {
    "phonk": {"slowed", "reverb", "8d", "remix"}, "lofi": {"slowed", "reverb", "8d", "remix"},
    "edm": {"remix"}, "drill": {"remix"},
}
GLOBAL_GENRES = {"phonk", "lofi", "edm", "drill"}
SHORT_GENRES = {"phonk", "lofi", "edm", "rap", "drill"}
LONG_GENRES = {"devotional", "sufi", "classical", "ghazal", "folk"}

GENRE_PHRASE = {
    "phonk": ("phonk", "drift phonk", "brazilian phonk", "aggressive phonk"),
    "lofi": ("lofi", "lofi chill", "lofi beats"),
    "rap": ("rap songs", "hip hop songs", "rap hits"),
    "drill": ("drill",),
    "edm": ("edm", "dance", "electronic"),
    "sad": ("sad songs", "emotional songs", "heartbreak songs"),
    "romantic": ("romantic songs", "love songs"),
    "party": ("party songs", "dance songs"),
    "sufi": ("sufi songs", "qawwali"),
    "ghazal": ("ghazal",),
    "folk": ("folk songs", "lok geet"),
    "classical": ("classical songs", "raag"),
    "rock": ("rock songs", "band songs"),
    "acoustic": ("acoustic songs", "unplugged"),
    "retro": ("old songs", "evergreen songs", "90s songs", "80s songs"),
    "pop": ("pop songs",),
    "kpop": ("kpop",), "jpop": ("jpop",), "cpop": ("cpop",), "vpop": ("vpop",),
    "opm": ("opm songs",), "latin": ("latin songs",), "afrobeats": ("afrobeats",),
    "film": ("film songs",), "band": ("band songs",),
}
DEVOTIONAL_DEFAULT = {
    "hindi": "bhajan", "punjabi": "shabad gurbani", "urdu": "naat sharif",
    "arabic": "nasheed", "english": "worship songs", "bengali": "bhaktigeeti",
}
SUFFIX = ("songs", "best songs", "hit songs", "new songs")
MODS = ("", "new", "best", "top", "latest", "popular", "hit")

_RANGES = (
    (0x0900, 0x097F, "hindi"), (0x0980, 0x09FF, "bengali"), (0x0A00, 0x0A7F, "punjabi"),
    (0x0A80, 0x0AFF, "gujarati"), (0x0B80, 0x0BFF, "tamil"), (0x0C00, 0x0C7F, "telugu"),
    (0x0C80, 0x0CFF, "kannada"), (0x0D00, 0x0D7F, "malayalam"), (0x0D80, 0x0DFF, "sinhala"),
    (0x0E00, 0x0E7F, "thai"), (0x0400, 0x04FF, "russian"), (0xAC00, 0xD7AF, "korean"),
    (0x1100, 0x11FF, "korean"), (0x3040, 0x30FF, "japanese"), (0x4E00, 0x9FFF, "chinese"),
)


def _ascii(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").replace("\u0131", "i")
    return "".join(c for c in s if not unicodedata.combining(c))


def _tok(s: str) -> str:
    return re.sub(r"[\W_]+", " ", _ascii(s).lower()).strip()


def _rx(words: str):
    return re.compile(r"(?<!\w)(?:%s)(?!\w)" % words)


_KW_LANG = [(l, _rx(p)) for l, p in (
    ("bhojpuri", "bhojpuri"), ("haryanvi", "haryanvi|haryanavi"), ("marathi", "marathi"),
    ("gujarati", "gujarati|garba"), ("punjabi", "punjabi|panjabi|bhangra"),
    ("bengali", "bangla|bengali|bangali|rabindra sangeet|nazrul"),
    ("urdu", "urdu|pakistani|coke studio|hum tv|ary digital|geo tv|drama ost"),
    ("pashto", "pashto|pashtu|pukhto"), ("tamil", "tamil|kollywood"),
    ("telugu", "telugu|tollywood"), ("kannada", "kannada|sandalwood"),
    ("malayalam", "malayalam|mollywood"), ("nepali", "nepali|nepal"),
    ("sinhala", "sinhala|sri lanka"), ("hindi", "hindi|bollywood"),
    ("arabic", "arabic|khaleeji|egyptian|lebanese|arab"), ("persian", "persian|farsi|iranian"),
    ("turkish", "turkish|turkce|turk"), ("korean", "k pop|kpop|korean"),
    ("japanese", "j pop|jpop|anime|japanese"), ("chinese", "mandarin|cantopop|c pop|chinese"),
    ("indonesian", "indonesia|indonesian"), ("malay", "malaysia|malay"),
    ("filipino", "opm|tagalog|filipino|pinoy"), ("thai", "thai"),
    ("vietnamese", "vietnam|vpop|v pop"), ("russian", "russian"),
    ("spanish", "reggaeton|latino|latin|spanish|corridos|en espanol"),
    ("portuguese", "brazil|funk brasil|sertanejo|forro|portugues"),
    ("french", "french|chanson"), ("german", "deutsch|german"),
    ("italian", "italian|italiano"), ("african", "afrobeats?|amapiano|naija|afro"),
    ("english", "english"),
)]

_KW_GENRE = [(g, _rx(p)) for g, p in (
    ("phonk", "phonk|drift|montagem|baile funk|funk brasileiro"),
    ("drill", "drill"),
    ("rap", "rap|hip hop|hiphop|cypher|freestyle|diss track"),
    ("lofi", "lofi|lo fi|chill beats"),
    ("edm", "edm|techno|dubstep|trance|electro house|big room|progressive house|club mix|dj remix"),
    ("devotional", "bhajan|aarti|mantra|kirtan|devotional|chalisa|naat|nasheed|hamd|shabad|gurbani|worship|gospel"),
    ("sufi", "qawwali|sufi"), ("ghazal", "ghazal"),
    ("classical", "classical|raag|raga|carnatic|rabindra sangeet|rabindrasangeet"),
    ("folk", "folk|lok geet|lokgeet|baul|bhatiali"),
    ("sad", "sad|broken|heartbreak|bewafa|judai|alvida|gham|tanha|emotional|dard"),
    ("romantic", "romantic|love song|pyar|pyaar|ishq|mohabbat|prem"),
    ("party", "party|dance|nacho"),
    ("rock", "rock|metal|punk|grunge"),
    ("acoustic", "acoustic|unplugged|stripped"),
    ("retro", "retro|evergreen|purane|old song|90s|80s|70s|60s|golden era"),
)]

# ---- GROUPS ko index me badlo ------------------------------------------------
_G = []          # (lang, genres tuple, names tuple)
_NAME = {}       # tok -> {"name": canonical, "groups": [idx], "rx": regex}
for _line in GROUPS.strip().splitlines():
    _l, _g, _n = _line.split("|")
    _names = tuple(x.strip() for x in _n.split(";") if x.strip())
    _G.append(("" if _l == "-" else _l, tuple(x for x in _g.split(",") if x), _names))
    for _x in _names:
        _t = _tok(_x)
        if not _t:
            continue
        _e = _NAME.setdefault(_t, {"name": _x, "groups": [],
                                   "rx": re.compile(r"(?<!\w)%s(?!\w)" % re.escape(_t))})
        _e["groups"].append(len(_G) - 1)


def _segments(title: str) -> list:
    parts = re.split(r"\s[-\u2013\u2014|]\s|[|,&()\[\]]|\sx\s|\sft\.?\s|\sfeat\.?\s", title or "", flags=re.I)
    return [_tok(p) for p in parts if _tok(p)]


def _find_artist(title: str, channel: str):
    ch, ti, segs = _tok(channel), _tok(title), None
    best = None  # (score, len, tok)
    for t, e in _NAME.items():
        score = 0
        if t in AMBIGUOUS or len(t) <= 3:
            if ch == t or ch.startswith(t + " "):
                score = 3
            else:
                if segs is None:
                    segs = _segments(title)
                if t in segs:
                    score = 2
        elif e["rx"].search(ch):
            score = 3
        elif e["rx"].search(ti):
            score = 2
        if score and (best is None or (score, len(t)) > best[:2]):
            best = (score, len(t), t)
    if not best:
        return "", []
    e = _NAME[best[2]]
    return e["name"], e["groups"]


def _script_lang(text: str) -> str:
    c = {}
    for ch in text:
        o = ord(ch)
        for lo, hi, name in _RANGES:
            if lo <= o <= hi:
                c[name] = c.get(name, 0) + 1
                break
        else:
            if 0x0600 <= o <= 0x06FF:
                c["arab"] = c.get("arab", 0) + 1
    if c.get("japanese"):
        c.pop("chinese", None)
    if not c:
        return ""
    name = max(c, key=c.get)
    if c[name] < 2:
        return ""
    if name == "arab":
        if re.search("[\u0679\u0688\u0691\u06BA\u06D2\u06BE\u06C1]", text):
            return "urdu"
        if "\u06CC" in text and not re.search("[\u064A\u0629\u0649]", text):
            return "persian"
        return "arabic"
    return name


def _clean_channel(ch: str) -> str:
    c = re.sub(r"(?i)\s*-\s*topic$|vevo$|\bofficial\b|\bmusic\b|\brecords?\b|\bentertainment\b|\bchannel\b", "", ch or "")
    c = re.sub(r"\s+", " ", c).strip(" -|")
    n = _tok(c)
    return "" if (len(n) < 3 or n in LABELS) else c


@dataclass
class Taste:
    lang: str = ""
    genre: str = ""
    artist: str = ""
    related: tuple = ()
    allow: frozenset = frozenset()
    word: str = ""

    @property
    def empty(self) -> bool:
        return not (self.lang or self.genre or self.artist)

    @property
    def label(self) -> str:
        return "/".join(x for x in (self.lang, self.genre) if x) or (self.artist or "mix")

    @property
    def min_sec(self) -> int:
        return 60 if self.genre in SHORT_GENRES else 90

    @property
    def max_sec(self) -> int:
        return 1500 if self.genre in LONG_GENRES else 600


def read(title: str, channel: str = "") -> Taste:
    """Gaane ke title + channel se uska 'mood' (Taste) nikaalo."""
    title, channel = title or "", channel or ""
    text = f"{title} {channel}"
    ttok = _tok(text)
    name, gidx = _find_artist(title, channel)

    lang = _script_lang(text)
    if not lang or lang == "hindi":
        for l, rx in _KW_LANG:
            if rx.search(ttok):
                if not lang or l in ("marathi", "nepali", "bhojpuri", "haryanvi", "punjabi"):
                    lang = l
                break
    if not lang and gidx:
        lang = _G[gidx[0]][0]

    genre, word = "", ""
    for g, rx in _KW_GENRE:
        m = rx.search(ttok)
        if m:
            genre, word = g, m.group(0)
            break
    if not genre and gidx:
        for i in gidx:
            if _G[i][1]:
                genre = _G[i][1][0]
                break

    if not name:
        name = _clean_channel(channel)

    sel = [i for i in gidx if _G[i][0] == lang] or gidx
    rel, seen = [], {_tok(name)}
    for i in sel:
        for n in _G[i][2]:
            if _tok(n) not in seen:
                seen.add(_tok(n))
                rel.append(n)

    allow = {w for w in ALLOWABLE if w in ttok} | GENRE_ALLOW.get(genre, set())
    return Taste(lang, genre, name, tuple(rel), frozenset(allow), word)


def is_blocked(title: str, allow, *term_groups) -> bool:
    """True = ye title autoplay ke layak nahi (podcast, live, jukebox...)."""
    t = f" {(title or '').lower()} "
    if re.search(r"megamix|mixtape|dj mix|nonstop mix", t) and "mix" not in allow:
        return True
    for group in term_groups:
        for term in group:
            if term in allow:
                continue
            if term == "mix":
                if re.search(r"\bmix\b", t):
                    return True
            elif term in t:
                return True
    return False


def _genre_queries(t: Taste, rnd) -> list:
    lw = LANG_WORD.get(t.lang, "")
    if t.genre == "devotional":
        phr = (t.word or DEVOTIONAL_DEFAULT.get(t.lang, "devotional songs"),)
    else:
        phr = GENRE_PHRASE.get(t.genre)
    qs = []
    if phr:
        for p in rnd.sample(list(phr), len(phr)):
            if lw:
                qs.append(f"{lw} {p}")
            if not lw or t.genre in GLOBAL_GENRES:
                qs.append(p)
    elif t.lang:
        gl = lw or "english"
        qs = [f"{rnd.choice(MODS)} {gl} songs".strip(), f"{gl} hit songs",
              f"{gl} {rnd.choice(('romantic', 'sad', 'new', 'popular'))} songs"]
    out = []
    for q in qs[:3]:
        if rnd.random() < 0.4 and not q.startswith(MODS[1:]):
            q = f"{rnd.choice(MODS[1:])} {q}"
        out.append(q)
    return out


def build_plan(t: Taste, avoid_same: bool = False, rnd=random) -> list:
    """[(search query, artist jo result me hona chahiye, artist-rule dhila?)]"""
    kinds = []
    if t.artist and not avoid_same:
        kinds.append(("A", 25))
    if t.related:
        kinds.append(("B", 40))
    kinds.append(("C", 35))
    first = rnd.choices([k for k, _ in kinds], weights=[w for _, w in kinds])[0]
    order = [first] + [k for k, _ in kinds if k != first]

    plan = []
    for k in order:
        if k == "A":
            plan.append((f"{t.artist} {rnd.choice(SUFFIX)}", t.artist, True))
        elif k == "B":
            for rel in rnd.sample(list(t.related), min(2, len(t.related))):
                plan.append((f"{rel} {rnd.choice(SUFFIX)}", rel, False))
        else:
            plan.extend((q, "", False) for q in _genre_queries(t, rnd))
    return plan[:6]
